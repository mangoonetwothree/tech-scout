import * as Collapsible from "@radix-ui/react-collapsible"
import {
  ArrowLeft, BookOpen, Check, ChevronDown, CircleAlert, CircleStop, Clipboard,
  Clock3, ExternalLink, FileSearch, History, LoaderCircle, Menu, Plus, RefreshCw,
  Search, ShieldCheck, Sparkles, X,
} from "lucide-react"
import { FormEvent, useEffect, useState } from "react"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { api } from "@/api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { cn } from "@/lib/utils"
import type { Evidence, Task, TaskStatus, TimelineEvent } from "@/types"

const examples = [
  "比较 LangGraph、OpenAI Agents SDK 和 CrewAI，选择适合企业知识助手的方案",
  "寻找支持自托管、Apache-2.0、PostgreSQL 和中文文档的 Agent 平台",
  "比较三个开源 Text-to-SQL 项目的活跃度、部署复杂度和许可证",
]

const statusText: Record<TaskStatus, string> = {
  created: "待开始", clarifying: "待澄清", planning: "正在规划", researching: "正在研究",
  verifying: "核验证据", replanning: "补充研究", reporting: "生成报告", completed: "已完成",
  failed: "失败", cancelled: "已取消", paused: "已暂停",
}

function navigate(path: string) {
  history.pushState({}, "", path)
  window.dispatchEvent(new PopStateEvent("popstate"))
}

function split(value: string) {
  return value.split(/[，,\n]/).map(item => item.trim()).filter(Boolean)
}

function StatusBadge({ status }: { status: TaskStatus }) {
  const done = status === "completed"
  const bad = status === "failed" || status === "cancelled"
  return <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium", done ? "bg-emerald-50 text-emerald-700" : bad ? "bg-red-50 text-red-700" : "bg-indigo-50 text-indigo-700")}>
    {done ? <Check className="size-3" /> : bad ? <CircleAlert className="size-3" /> : <LoaderCircle className={cn("size-3", status !== "created" && "animate-spin")} />}{statusText[status]}
  </span>
}

function Shell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false)
  return <div className="min-h-screen bg-slate-50">
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1500px] items-center justify-between px-4 sm:px-6">
        <button onClick={() => navigate("/")} className="flex items-center gap-3 text-left">
          <span className="grid size-9 place-items-center rounded-xl bg-indigo-600 text-white"><Search className="size-5" /></span>
          <span><strong className="block leading-4">TechScout</strong><span className="text-xs text-slate-500">可追溯技术调研 Agent</span></span>
        </button>
        <nav className="hidden items-center gap-1 sm:flex">
          <Button variant="ghost" onClick={() => navigate("/")}><Plus className="size-4" />新建调研</Button>
          <Button variant="ghost" onClick={() => navigate("/history")}><History className="size-4" />任务历史</Button>
        </nav>
        <Button variant="ghost" size="icon" className="sm:hidden" onClick={() => setOpen(!open)} aria-label="打开导航"><Menu /></Button>
      </div>
      {open && <nav className="space-y-1 border-t p-3 sm:hidden"><Button className="w-full justify-start" variant="ghost" onClick={() => navigate("/")}><Plus />新建调研</Button><Button className="w-full justify-start" variant="ghost" onClick={() => navigate("/history")}><History />任务历史</Button></nav>}
    </header>
    {children}
  </div>
}

function NewTaskPage() {
  const [question, setQuestion] = useState("")
  const [advanced, setAdvanced] = useState(false)
  const [candidates, setCandidates] = useState("")
  const [constraints, setConstraints] = useState("")
  const [dimensions, setDimensions] = useState("")
  const [timeRange, setTimeRange] = useState("latest")
  const [error, setError] = useState("")
  const [submitting, setSubmitting] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (question.trim().length < 10) return setError("请至少输入 10 个字符，说明要调研的问题")
    setSubmitting(true); setError("")
    try {
      const task = await api.create({ question, candidates: split(candidates), hard_constraints: split(constraints), comparison_dimensions: split(dimensions), time_range: timeRange })
      await api.action(task.id, "start")
      navigate(`/tasks/${task.id}`)
    } catch (err) { setError(err instanceof Error ? err.message : "创建失败"); setSubmitting(false) }
  }

  return <Shell><main className="mx-auto max-w-5xl px-4 py-12 sm:px-6 sm:py-20">
    <section className="mb-10 text-center"><div className="mx-auto mb-5 grid size-14 place-items-center rounded-2xl bg-indigo-600 text-white shadow-lg shadow-indigo-200"><Sparkles /></div><h1 className="text-3xl font-bold tracking-tight sm:text-5xl">把技术问题变成可靠决策</h1><p className="mx-auto mt-4 max-w-2xl text-base leading-7 text-slate-600 sm:text-lg">自动规划、检索并核验证据，生成每条结论都可回溯来源的技术选型报告。</p></section>
    <Card className="border-slate-200/80 shadow-xl shadow-slate-200/50"><form onSubmit={submit}>
      <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><FileSearch className="size-5 text-indigo-600" />你想调研什么？</CardTitle></CardHeader>
      <CardContent className="space-y-5"><Textarea autoFocus value={question} onChange={e => setQuestion(e.target.value)} maxLength={2000} className="min-h-36 text-base" placeholder="例如：比较 LangGraph、OpenAI Agents SDK 和 CrewAI，要求支持人工介入、状态恢复和 Python…" /><div className="flex justify-between text-xs text-slate-400"><span>{error && <span className="text-red-600">{error}</span>}</span><span>{question.length}/2000</span></div>
        <Collapsible.Root open={advanced} onOpenChange={setAdvanced}><Collapsible.Trigger asChild><Button type="button" variant="ghost" className="w-full justify-between border-y border-slate-100 rounded-none"><span>高级选项 <span className="font-normal text-slate-400">（可选）</span></span><ChevronDown className={cn("size-4 transition-transform", advanced && "rotate-180")} /></Button></Collapsible.Trigger><Collapsible.Content className="grid gap-4 pt-5 sm:grid-cols-2"><Field label="候选方案" hint="最多 8 个，用逗号分隔"><Input value={candidates} onChange={e => setCandidates(e.target.value)} placeholder="LangGraph, CrewAI" /></Field><Field label="硬性约束" hint="最多 10 条"><Input value={constraints} onChange={e => setConstraints(e.target.value)} placeholder="支持 Python, 可自托管" /></Field><Field label="比较维度"><Input value={dimensions} onChange={e => setDimensions(e.target.value)} placeholder="生态, 持久化, 许可证" /></Field><Field label="时间范围"><select value={timeRange} onChange={e => setTimeRange(e.target.value)} className="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-indigo-500"><option value="latest">优先最新资料</option><option value="1y">最近一年</option><option value="3y">最近三年</option></select></Field></Collapsible.Content></Collapsible.Root>
        <Button size="lg" className="w-full text-base" disabled={submitting}>{submitting ? <LoaderCircle className="animate-spin" /> : <Search />}开始调研</Button>
      </CardContent>
    </form></Card>
    <section className="mt-10"><p className="mb-3 text-sm font-medium text-slate-500">试试这些问题</p><div className="grid gap-3 sm:grid-cols-3">{examples.map(example => <button key={example} onClick={() => setQuestion(example)} className="rounded-xl border border-slate-200 bg-white p-4 text-left text-sm leading-6 text-slate-600 transition hover:border-indigo-300 hover:text-indigo-700">{example}</button>)}</div></section>
  </main></Shell>
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return <label className="space-y-2"><span className="text-sm font-medium">{label} {hint && <span className="font-normal text-slate-400">{hint}</span>}</span>{children}</label>
}

function HistoryPage() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [filter, setFilter] = useState("")
  const [loading, setLoading] = useState(true)
  useEffect(() => { setLoading(true); api.list(filter).then(setTasks).finally(() => setLoading(false)) }, [filter])
  return <Shell><main className="mx-auto max-w-6xl px-4 py-10 sm:px-6"><div className="mb-8 flex flex-wrap items-end justify-between gap-4"><div><h1 className="text-3xl font-bold">任务历史</h1><p className="mt-2 text-slate-500">查看报告、轨迹，或恢复中断的调研。</p></div><select value={filter} onChange={e => setFilter(e.target.value)} className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm"><option value="">全部状态</option><option value="completed">已完成</option><option value="researching">运行中</option><option value="failed">失败</option><option value="cancelled">已取消</option></select></div>
    {loading ? <div className="grid place-items-center py-24"><LoaderCircle className="animate-spin text-indigo-600" /></div> : tasks.length === 0 ? <Card><CardContent className="py-20 text-center"><BookOpen className="mx-auto mb-4 size-10 text-slate-300" /><p className="text-slate-500">还没有调研任务</p><Button className="mt-5" onClick={() => navigate("/")}><Plus />新建调研</Button></CardContent></Card> : <div className="space-y-3">{tasks.map(task => <button key={task.id} onClick={() => navigate(`/tasks/${task.id}`)} className="flex w-full flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-5 text-left transition hover:border-indigo-300 hover:shadow-md sm:flex-row sm:items-center sm:justify-between"><div className="min-w-0"><h2 className="truncate font-semibold">{task.title}</h2><p className="mt-2 line-clamp-2 text-sm text-slate-500">{task.summary || task.question}</p><p className="mt-3 flex items-center gap-1.5 text-xs text-slate-400"><Clock3 className="size-3.5" />{new Date(task.created_at).toLocaleString()}</p></div><StatusBadge status={task.status} /></button>)}</div>}
  </main></Shell>
}

function TaskPage({ id }: { id: string }) {
  const [task, setTask] = useState<Task | null>(null)
  const [events, setEvents] = useState<TimelineEvent[]>([])
  const [report, setReport] = useState("")
  const [selected, setSelected] = useState<Evidence | null>(null)
  const [error, setError] = useState("")
  const [answers, setAnswers] = useState<string[]>([])

  const refresh = () => api.get(id).then(value => { setTask(value); setReport(value.report_markdown || report) }).catch(err => setError(err.message))
  useEffect(() => { refresh() }, [id])
  useEffect(() => {
    const source = new EventSource(`/api/tasks/${id}/events`)
    const types = ["task.status.changed", "plan.created", "subtask.started", "tool.started", "tool.completed", "evidence.added", "verification.completed", "replan.started", "report.delta", "task.completed", "task.failed"]
    types.forEach(type => source.addEventListener(type, event => {
      const message = event as MessageEvent
      const data = JSON.parse(message.data)
      setEvents(current => current.some(item => item.id === Number(message.lastEventId)) ? current : [...current, { id: Number(message.lastEventId), type, data, at: new Date() }])
      if (type === "report.delta") setReport(current => current + String(data.delta || ""))
      if (["task.status.changed", "plan.created", "evidence.added", "task.completed", "task.failed"].includes(type)) refresh()
    }))
    source.onerror = () => { if (task?.status === "completed") source.close() }
    return () => source.close()
  }, [id])

  async function action(name: "cancel" | "resume" | "retry") { try { await api.action(id, name); refresh() } catch (err) { setError(err instanceof Error ? err.message : "操作失败") } }
  async function clarify(event: FormEvent) { event.preventDefault(); try { await api.clarify(id, answers); refresh() } catch (err) { setError(err instanceof Error ? err.message : "提交失败") } }
  async function copy() { await navigator.clipboard.writeText(report); }
  function clickCitation(event: React.MouseEvent) { const link = (event.target as HTMLElement).closest<HTMLAnchorElement>('a[href^="#source-"]'); if (link) { event.preventDefault(); const index = Number(link.hash.replace("#source-", "")) - 1; setSelected(task?.evidence[index] || null) } }

  if (!task) return <Shell><main className="grid min-h-[70vh] place-items-center">{error || <LoaderCircle className="animate-spin text-indigo-600" />}</main></Shell>
  const terminal = ["completed", "failed", "cancelled"].includes(task.status)
  return <Shell><main className="mx-auto max-w-[1500px] px-4 py-6 sm:px-6">
    <div className="mb-5 flex flex-wrap items-start justify-between gap-4"><div className="min-w-0"><button onClick={() => navigate("/history")} className="mb-3 flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900"><ArrowLeft className="size-4" />返回历史</button><h1 className="max-w-4xl text-xl font-bold sm:text-2xl">{task.title}</h1><div className="mt-3 flex items-center gap-3"><StatusBadge status={task.status} /><span className="text-xs text-slate-400">{new Date(task.created_at).toLocaleString()}</span></div></div><div className="flex gap-2">{!terminal && <Button variant="outline" onClick={() => action("cancel")}><CircleStop className="size-4" />取消</Button>}{task.status === "failed" && <Button onClick={() => action("retry")}><RefreshCw className="size-4" />重试</Button>}{["cancelled", "paused"].includes(task.status) && <Button onClick={() => action("resume")}><RefreshCw className="size-4" />恢复</Button>}{report && <Button variant="outline" onClick={copy}><Clipboard className="size-4" />复制报告</Button>}</div></div>
    {error && <div className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</div>}
    {task.status === "clarifying" && <Card className="mb-5 border-indigo-200 bg-indigo-50/50"><CardHeader><CardTitle className="text-base">需要你补充信息</CardTitle></CardHeader><CardContent><form onSubmit={clarify} className="space-y-4">{task.options.clarification_questions?.map((question, index) => <Field key={question} label={question}><Input required value={answers[index] || ""} onChange={event => setAnswers(current => { const next = [...current]; next[index] = event.target.value; return next })} placeholder="请输入回答" /></Field>)}<Button type="submit" disabled={!task.options.clarification_questions?.every((_, index) => answers[index]?.trim())}>提交并继续</Button></form></CardContent></Card>}
    {task.error && <div className="mb-4 flex gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"><CircleAlert className="mt-0.5 size-4 shrink-0" /><div><strong>{task.error.code}</strong><p className="mt-1">{task.error.message}</p></div></div>}
    <div className="grid gap-5 lg:grid-cols-[380px_minmax(0,1fr)]">
      <aside className="space-y-5"><Card><CardHeader><CardTitle className="text-base">研究计划</CardTitle></CardHeader><CardContent className="space-y-3">{task.plan?.subtasks?.map((item, index) => <div key={item.id} className="flex gap-3 rounded-xl bg-slate-50 p-3"><span className="grid size-6 shrink-0 place-items-center rounded-full bg-indigo-100 text-xs font-semibold text-indigo-700">{index + 1}</span><div><p className="text-sm font-medium leading-5">{item.title}</p><p className="mt-1 text-xs text-slate-500">{item.objective}</p></div></div>) || <p className="text-sm text-slate-400">正在生成研究计划…</p>}</CardContent></Card>
        <Card><CardHeader><CardTitle className="text-base">执行轨迹</CardTitle></CardHeader><CardContent>{events.length ? <div className="space-y-0">{events.slice(-30).map(item => <div key={item.id} className="relative flex gap-3 pb-5 last:pb-0"><span className="relative z-10 mt-1 size-2 shrink-0 rounded-full bg-indigo-500 ring-4 ring-indigo-50" /><div className="-mt-1"><p className="text-sm">{eventLabel(item)}</p><time className="text-xs text-slate-400">{item.at.toLocaleTimeString()}</time></div><span className="absolute bottom-0 left-[3px] top-3 w-px bg-slate-200 last:hidden" /></div>)}</div> : <p className="text-sm text-slate-400">等待实时事件…</p>}</CardContent></Card></aside>
      <section className="min-w-0"><Card className="min-h-[700px]"><CardHeader className="flex-row items-center justify-between border-b border-slate-100"><div><CardTitle>调研报告</CardTitle><p className="mt-1 text-xs text-slate-400">引用均可点击查看证据详情</p></div>{!terminal && <LoaderCircle className="size-5 animate-spin text-indigo-600" />}</CardHeader><CardContent className="pt-7">{report ? <article className="prose-techscout" onClick={clickCitation}><ReactMarkdown remarkPlugins={[remarkGfm]} urlTransform={url => url.startsWith("#source-") || /^https?:\/\//.test(url) ? url : ""}>{report}</ReactMarkdown></article> : <StagePlaceholder status={task.status} />}</CardContent></Card>
        {task.evidence.length > 0 && <Card className="mt-5"><CardHeader><CardTitle className="text-base">来源与证据（{task.evidence.length}）</CardTitle></CardHeader><CardContent className="grid gap-3 sm:grid-cols-2">{task.evidence.map((item, index) => <button id={`source-${index + 1}`} key={item.id} onClick={() => setSelected(item)} className="rounded-xl border border-slate-200 p-4 text-left hover:border-indigo-300"><span className="text-xs font-semibold text-indigo-600">[{index + 1}] · 来源等级 {item.source_tier}</span><p className="mt-1 line-clamp-2 text-sm font-medium">{item.title}</p><p className="mt-2 line-clamp-2 text-xs leading-5 text-slate-500">{item.summary}</p></button>)}</CardContent></Card>}
      </section>
    </div>
    {selected && <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/30" onClick={() => setSelected(null)}><aside className="h-full w-full max-w-lg overflow-y-auto bg-white p-6 shadow-2xl" onClick={event => event.stopPropagation()}><div className="flex justify-between"><span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700">来源等级 {selected.source_tier}</span><Button size="icon" variant="ghost" onClick={() => setSelected(null)} aria-label="关闭"><X /></Button></div><h2 className="mt-6 text-xl font-bold">{selected.title}</h2><p className="mt-5 text-sm font-medium">支持的主张</p><p className="mt-2 text-sm leading-6 text-slate-600">{selected.claim}</p><p className="mt-5 text-sm font-medium">证据摘要</p><p className="mt-2 text-sm leading-6 text-slate-600">{selected.summary}</p>{selected.quote && <blockquote className="mt-5 border-l-2 border-indigo-300 bg-slate-50 p-4 text-sm leading-6 text-slate-600">{selected.quote}</blockquote>}<a href={selected.url} target="_blank" rel="noreferrer" className="mt-6 inline-flex items-center gap-2 text-sm font-medium text-indigo-600 hover:underline"><ExternalLink className="size-4" />打开原始来源</a></aside></div>}
  </main></Shell>
}

function eventLabel(event: TimelineEvent) {
  const labels: Record<string, string> = { "task.status.changed": `状态变为“${statusText[event.data.status as TaskStatus] || event.data.status}”`, "plan.created": "研究计划已生成", "subtask.started": `开始：${event.data.title}`, "tool.started": `调用 ${event.data.tool}`, "tool.completed": `${event.data.tool} ${event.data.status === "completed" ? "调用完成" : "调用失败"}`, "evidence.added": `新增证据：${event.data.title}`, "verification.completed": "证据核验完成", "replan.started": `开始第 ${event.data.attempt} 次补充研究`, "report.delta": "正在撰写报告", "task.completed": "调研任务完成", "task.failed": "任务执行失败" }
  return labels[event.type] || event.type
}

function StagePlaceholder({ status }: { status: TaskStatus }) {
  return <div className="grid min-h-[520px] place-items-center text-center"><div><span className="mx-auto grid size-14 place-items-center rounded-2xl bg-indigo-50 text-indigo-600">{status === "verifying" ? <ShieldCheck /> : <Search className="animate-pulse" />}</span><h2 className="mt-5 font-semibold">{statusText[status]}</h2><p className="mt-2 text-sm text-slate-500">报告会在研究过程中逐步显示在这里。</p></div></div>
}

export default function App() {
  const [path, setPath] = useState(location.pathname)
  useEffect(() => { const update = () => setPath(location.pathname); addEventListener("popstate", update); return () => removeEventListener("popstate", update) }, [])
  const match = path.match(/^\/tasks\/([0-9a-f-]+)$/)
  if (match) return <TaskPage id={match[1]} />
  if (path === "/history") return <HistoryPage />
  return <NewTaskPage />
}
