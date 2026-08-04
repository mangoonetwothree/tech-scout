import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import select

from .config import get_settings
from .database import SessionLocal
from .llm import markdown, structured
from .models import Evidence, ResearchPlan, Task, TaskEvent
from .schemas import EvidenceOutput, ResearchBrief, ResearchPlanOutput, TaskCreate, UnderstandingOutput
from .tools import ToolError, fetch_page, get_github_repo, github_repo_from_url, search_web


class GraphState(TypedDict, total=False):
    task_id: str
    brief: dict
    subtasks: list[dict]
    raw_findings: list[dict]
    evidence: list[dict]
    coverage: dict
    conflicts: list[dict]
    replan_count: int
    needs_replan: bool
    report_markdown: str


async def emit(task_id: str, event_type: str, data: dict) -> None:
    async with SessionLocal() as session:
        session.add(TaskEvent(task_id=task_id, event_type=event_type, data=data))
        await session.commit()


async def set_status(task_id: str, status: str, checkpoint: str | None = None) -> None:
    async with SessionLocal() as session:
        task = await session.get(Task, task_id)
        if not task:
            return
        task.status = status
        if checkpoint:
            task.last_checkpoint = checkpoint
        await session.commit()
    await emit(task_id, "task.status.changed", {"status": status, "checkpoint": checkpoint})


async def understand_request(state: GraphState) -> GraphState:
    await set_status(state["task_id"], "planning", "understand_request")
    async with SessionLocal() as session:
        task = await session.get(Task, state["task_id"])
        request = TaskCreate(question=task.question, **task.options)
    prompt = f"从请求提取 ResearchBrief。用户显式填写的候选与约束必须原样保留。只有候选无法识别、硬约束直接冲突或缺少会改变结论的必要条件时，才提出最多 3 个澄清问题；否则 clarification_questions 为空。\n{request.model_dump_json()}"
    output = await structured(prompt, UnderstandingOutput)
    if output.clarification_questions:
        async with SessionLocal() as session:
            task = await session.get(Task, state["task_id"])
            task.options = {**task.options, "clarification_questions": output.clarification_questions}
            await session.commit()
        await set_status(state["task_id"], "clarifying", "understand_request")
        answers = interrupt({"questions": output.clarification_questions})
        output = await structured(f"{prompt}\n用户澄清回答：{json.dumps(answers, ensure_ascii=False)}。现在必须返回空 clarification_questions。", UnderstandingOutput)
        async with SessionLocal() as session:
            task = await session.get(Task, state["task_id"])
            task.options = {key: value for key, value in task.options.items() if key != "clarification_questions"}
            await session.commit()
    return {"brief": output.brief.model_dump(), "replan_count": state.get("replan_count", 0)}


async def create_plan(state: GraphState) -> GraphState:
    replanning = bool(state.get("subtasks"))
    await set_status(state["task_id"], "replanning" if replanning else "planning", "create_plan")
    prompt = "生成 2-5 个不重复、可独立并发的研究子任务，每条硬约束至少覆盖一次。"
    if replanning:
        prompt += f"这是补充研究，仅覆盖未满足项：{json.dumps(state.get('coverage', {}), ensure_ascii=False)}"
        await emit(state["task_id"], "replan.started", {"attempt": state.get("replan_count", 0) + 1})
    plan = await structured(f"{prompt}\nResearchBrief: {json.dumps(state['brief'], ensure_ascii=False)}", ResearchPlanOutput)
    subtasks = [item.model_dump() for item in plan.subtasks]
    version = state.get("replan_count", 0) + 1
    allowed_urls = {page.get("url", "").rstrip("/") for finding in state["raw_findings"] for page in finding["pages"]}
    async with SessionLocal() as session:
        session.add(ResearchPlan(task_id=state["task_id"], version=version, plan={"subtasks": subtasks}))
        await session.commit()
    await emit(state["task_id"], "plan.created", {"version": version, "subtasks": subtasks})
    return {"subtasks": subtasks, "replan_count": state.get("replan_count", 0) + (1 if replanning else 0)}


async def call_tool(task_id: str, name: str, args: dict, function):
    call_id = str(uuid.uuid4())
    await emit(task_id, "tool.started", {"id": call_id, "tool": name, "args": args})
    started = datetime.now(timezone.utc)
    for attempt in range(3):
        try:
            result = await function(**args)
            await emit(task_id, "tool.completed", {"id": call_id, "tool": name, "status": "completed", "duration_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000)})
            return result
        except ToolError as error:
            if not error.retryable or attempt == 2:
                await emit(task_id, "tool.completed", {"id": call_id, "tool": name, "status": "failed", "code": error.code})
                raise
            await asyncio.sleep(2**attempt)


async def research_one(task_id: str, subtask: dict, semaphore: asyncio.Semaphore) -> dict:
    async with semaphore:
        await emit(task_id, "subtask.started", {"id": subtask["id"], "title": subtask["title"]})
        pages: list[dict] = []
        errors: list[dict] = []
        calls = 0
        for query in subtask["queries"][:2]:
            try:
                results = await call_tool(task_id, "search_web", {"query": query, "count": 5}, search_web)
                calls += 1
            except ToolError as error:
                errors.append({"code": error.code, "message": str(error)})
                continue
            for result in results[:2]:
                if calls >= 6:
                    break
                try:
                    repo = github_repo_from_url(result["url"])
                    page = await call_tool(task_id, "get_github_repo", {"owner": repo[0], "repo": repo[1]}, get_github_repo) if repo else await call_tool(task_id, "fetch_page", {"url": result["url"]}, fetch_page)
                    pages.append(page)
                    calls += 1
                except (ToolError, Exception) as error:
                    errors.append({"code": getattr(error, "code", "TOOL_FAILED"), "message": str(error)[:300]})
        return {"subtask": subtask, "pages": pages, "errors": errors, "status": "completed" if pages else "insufficient"}


async def dispatch_research(state: GraphState) -> GraphState:
    if not get_settings().brave_search_api_key:
        raise ToolError("TOOL_NOT_CONFIGURED", "BRAVE_SEARCH_API_KEY 未配置")
    await set_status(state["task_id"], "researching", "dispatch_research")
    semaphore = asyncio.Semaphore(get_settings().max_research_concurrency)
    findings = await asyncio.gather(*(research_one(state["task_id"], item, semaphore) for item in state["subtasks"]))
    return {"raw_findings": findings}


async def extract_evidence(state: GraphState) -> GraphState:
    await set_status(state["task_id"], "verifying", "extract_evidence")
    compact = [{"subtask": item["subtask"], "pages": item["pages"]} for item in state["raw_findings"]]
    prompt = "把工具结果转换成可引用证据。不得使用无 URL 内容；短引用最多 500 字；官方文档/仓库/Release 为 tier 1，标准/论文/维护者为 2，专业媒体为 3，社区为 4。\n" + json.dumps(compact, ensure_ascii=False)[:100_000]
    output = await structured(prompt, EvidenceOutput)
    seen: set[tuple[str, str]] = set()
    evidence: list[dict] = []
    async with SessionLocal() as session:
        for draft in output.items:
            key = (draft.url.rstrip("/"), draft.claim.strip().lower())
            if draft.url.rstrip("/") not in allowed_urls or key in seen:
                continue
            seen.add(key)
            item = {"id": str(uuid.uuid4()), **draft.model_dump(), "retrieved_at": datetime.now(timezone.utc).isoformat(), "status": "verified"}
            evidence.append(item)
            session.add(Evidence(id=item["id"], task_id=state["task_id"], claim=draft.claim, summary=draft.summary, quote=draft.quote, url=draft.url, title=draft.title, source_tier=draft.source_tier, candidate=draft.candidate, metadata_json={"constraints": draft.constraints, "published_at": draft.published_at, "retrieved_at": item["retrieved_at"]}))
        await session.commit()
    for item in evidence:
        await emit(state["task_id"], "evidence.added", {k: item[k] for k in ("id", "claim", "title", "url", "source_tier", "candidate")})
    return {"evidence": [*state.get("evidence", []), *evidence]}


async def verify_evidence(state: GraphState) -> GraphState:
    constraints = state["brief"].get("hard_constraints", [])
    coverage = {constraint: any(constraint in item.get("constraints", []) for item in state["evidence"]) for constraint in constraints}
    grouped: dict[tuple[str | None, str], list[dict]] = {}
    for item in state["evidence"]:
        grouped.setdefault((item.get("candidate"), item["claim"].lower()), []).append(item)
    conflicts = [{"candidate": key[0], "claim": key[1], "sources": [item["url"] for item in values]} for key, values in grouped.items() if len({item["summary"] for item in values}) > 1]
    needs_replan = (not all(coverage.values()) or not any(item["source_tier"] <= 2 for item in state["evidence"])) and state.get("replan_count", 0) < get_settings().max_replans
    await emit(state["task_id"], "verification.completed", {"coverage": coverage, "conflicts": conflicts, "needs_replan": needs_replan})
    return {"coverage": coverage, "conflicts": conflicts, "needs_replan": needs_replan}


def route_after_verification(state: GraphState) -> str:
    return "create_plan" if state["needs_replan"] else "write_report"


async def write_report(state: GraphState) -> GraphState:
    await set_status(state["task_id"], "reporting", "write_report")
    numbered = [{"number": index, **item} for index, item in enumerate(state["evidence"], 1)]
    prompt = f"""根据 ResearchBrief、验证结果和编号证据生成报告。固定章节：执行摘要、用户需求与约束、候选方案对比、推荐结论及适用前提、风险与不确定性、证据冲突说明、来源列表。事实引用写成 [n](#source-n)，编号必须连续且只引用给定证据。没有证据就明确写“未找到足够证据”。来源列表每项使用 <a id=\"source-n\"></a> 开头。\nBrief: {json.dumps(state['brief'], ensure_ascii=False)}\nCoverage: {json.dumps(state['coverage'], ensure_ascii=False)}\nConflicts: {json.dumps(state['conflicts'], ensure_ascii=False)}\nEvidence: {json.dumps(numbered, ensure_ascii=False)}"""
    report = await markdown(prompt)
    for offset in range(0, len(report), 600):
        await emit(state["task_id"], "report.delta", {"delta": report[offset:offset + 600]})
    return {"report_markdown": report}


async def finalize_task(state: GraphState) -> GraphState:
    async with SessionLocal() as session:
        task = await session.get(Task, state["task_id"])
        task.report_markdown = state["report_markdown"]
        task.summary = state["report_markdown"].replace("#", "").strip()[:300]
        task.status = "completed"
        task.last_checkpoint = "finalize_task"
        task.completed_at = datetime.now(timezone.utc)
        await session.commit()
    await emit(state["task_id"], "task.completed", {"status": "completed"})
    return {}


def build_graph(checkpointer: AsyncPostgresSaver):
    graph = StateGraph(GraphState)
    for name, node in (("understand_request", understand_request), ("create_plan", create_plan), ("dispatch_research", dispatch_research), ("extract_evidence", extract_evidence), ("verify_evidence", verify_evidence), ("write_report", write_report), ("finalize_task", finalize_task)):
        graph.add_node(name, node)
    graph.add_edge(START, "understand_request")
    graph.add_edge("understand_request", "create_plan")
    graph.add_edge("create_plan", "dispatch_research")
    graph.add_edge("dispatch_research", "extract_evidence")
    graph.add_edge("extract_evidence", "verify_evidence")
    graph.add_conditional_edges("verify_evidence", route_after_verification, {"create_plan": "create_plan", "write_report": "write_report"})
    graph.add_edge("write_report", "finalize_task")
    graph.add_edge("finalize_task", END)
    return graph.compile(checkpointer=checkpointer)


running: dict[str, asyncio.Task] = {}


async def run_task(task_id: str, resume: bool = False, clarification: list[str] | None = None) -> None:
    try:
        async with AsyncPostgresSaver.from_conn_string(get_settings().checkpoint_url) as saver:
            await saver.setup()
            graph = build_graph(saver)
            config = {"configurable": {"thread_id": task_id}}
            graph_input = Command(resume=clarification) if clarification is not None else None if resume else {"task_id": task_id, "replan_count": 0, "evidence": []}
            await asyncio.wait_for(graph.ainvoke(graph_input, config), timeout=get_settings().max_task_seconds)
    except asyncio.CancelledError:
        await set_status(task_id, "cancelled")
    except Exception as error:
        async with SessionLocal() as session:
            task = await session.get(Task, task_id)
            if task and task.status != "cancelled":
                task.status = "failed"
                task.error = {"code": getattr(error, "code", "TASK_FAILED"), "message": str(error)[:500], "retryable": True}
                await session.commit()
        await emit(task_id, "task.failed", {"code": getattr(error, "code", "TASK_FAILED"), "message": str(error)[:500]})
    finally:
        running.pop(task_id, None)


def start_task(task_id: str, resume: bool = False, clarification: list[str] | None = None) -> bool:
    if task_id in running:
        return False
    running[task_id] = asyncio.create_task(run_task(task_id, resume, clarification))
    return True


def cancel_task(task_id: str) -> bool:
    task = running.get(task_id)
    if not task:
        return False
    task.cancel()
    return True
