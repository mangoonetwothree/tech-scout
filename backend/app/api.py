import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from .agent import cancel_task, emit, start_task
from .database import SessionLocal, get_session
from .models import Evidence, ResearchPlan, Task, TaskEvent
from .schemas import ClarificationRequest, TaskCreate, TaskRead

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


async def task_payload(session: AsyncSession, task: Task) -> TaskRead:
    plan = await session.scalar(select(ResearchPlan).where(ResearchPlan.task_id == task.id).order_by(desc(ResearchPlan.version)).limit(1))
    evidence = (await session.scalars(select(Evidence).where(Evidence.task_id == task.id))).all()
    payload = TaskRead.model_validate(task)
    payload.plan = plan.plan if plan else None
    payload.evidence = [{"id": item.id, "claim": item.claim, "summary": item.summary, "quote": item.quote, "url": item.url, "title": item.title, "source_tier": item.source_tier, "candidate": item.candidate, **item.metadata_json} for item in evidence]
    return payload


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
async def create_task(body: TaskCreate, session: AsyncSession = Depends(get_session)) -> TaskRead:
    task = Task(id=str(uuid.uuid4()), title=body.question[:80], question=body.question, options=body.model_dump(exclude={"question"}))
    session.add(task)
    await session.commit()
    await session.refresh(task)
    await emit(task.id, "task.status.changed", {"status": "created"})
    return await task_payload(session, task)


@router.get("", response_model=list[TaskRead])
async def list_tasks(task_status: str | None = Query(None, alias="status"), session: AsyncSession = Depends(get_session)) -> list[TaskRead]:
    query = select(Task).order_by(desc(Task.created_at))
    if task_status:
        query = query.where(Task.status == task_status)
    return [await task_payload(session, item) for item in (await session.scalars(query)).all()]


@router.get("/{task_id}", response_model=TaskRead)
async def get_task(task_id: str, session: AsyncSession = Depends(get_session)) -> TaskRead:
    task = await session.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return await task_payload(session, task)


@router.get("/{task_id}/report", response_model=TaskRead)
async def get_report(task_id: str, session: AsyncSession = Depends(get_session)) -> TaskRead:
    return await get_task(task_id, session)


@router.post("/{task_id}/start", status_code=202)
async def begin_task(task_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    task = await session.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.status != "created":
        raise HTTPException(409, "仅可启动新建任务")
    if not start_task(task_id):
        raise HTTPException(409, "任务已在运行")
    return {"task_id": task_id, "status": "accepted"}


@router.post("/{task_id}/cancel", status_code=202)
async def stop_task(task_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    task = await session.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if not cancel_task(task_id):
        raise HTTPException(409, "任务当前不可取消")
    return {"task_id": task_id, "status": "cancelling"}


@router.post("/{task_id}/clarify", status_code=202)
async def clarify_task(task_id: str, body: ClarificationRequest, session: AsyncSession = Depends(get_session)) -> dict:
    task = await session.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.status != "clarifying":
        raise HTTPException(409, "任务当前不需要澄清")
    if not start_task(task_id, resume=True, clarification=body.answers):
        raise HTTPException(409, "任务已在运行")
    return {"task_id": task_id, "status": "accepted"}


@router.post("/{task_id}/resume", status_code=202)
@router.post("/{task_id}/retry", status_code=202)
async def resume_task(task_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    task = await session.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.status not in {"failed", "cancelled", "paused"}:
        raise HTTPException(409, "任务当前不可恢复")
    if not start_task(task_id, resume=True):
        raise HTTPException(409, "任务已在运行")
    return {"task_id": task_id, "status": "accepted"}


@router.get("/{task_id}/events")
async def events(task_id: str, last_event_id: int | None = Header(None), after: int = 0):
    cursor = max(last_event_id or 0, after)

    async def stream():
        nonlocal cursor
        while True:
            async with SessionLocal() as session:
                rows = (await session.scalars(select(TaskEvent).where(TaskEvent.task_id == task_id, TaskEvent.id > cursor).order_by(TaskEvent.id))).all()
                task = await session.get(Task, task_id)
            for row in rows:
                cursor = row.id
                yield f"id: {row.id}\nevent: {row.event_type}\ndata: {json.dumps(row.data, ensure_ascii=False)}\n\n"
            if task and task.status in {"completed", "failed", "cancelled"} and not rows:
                break
            yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
