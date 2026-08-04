# TechScout

面向技术选型与开源项目调研的可追溯 Agent。输入自然语言问题后，TechScout 会生成研究计划，并发调用真实网页搜索、网页读取和 GitHub API，核验证据后输出带引用的 Markdown 报告。

## 架构

```text
React/Vite ── REST + SSE ── FastAPI ── LangGraph Supervisor
                                    ├─ Brave Search
                                    ├─ public page fetcher
                                    ├─ GitHub API
                                    └─ PostgreSQL (tasks/events/evidence/checkpoints)
```

前端统一使用 React、TypeScript、Vite、Tailwind CSS、shadcn/ui 本地组件模式和 Lucide React。后端使用 Python 3.11、FastAPI、Pydantic、LangGraph 与 PostgreSQL。

## 启动

1. 复制 `.env.example` 为 `.env`，至少填写 `OPENAI_API_KEY` 和 `BRAVE_SEARCH_API_KEY`。`GITHUB_TOKEN` 可选，但能提高 GitHub API 限额。
2. 运行 `docker compose up --build`。
3. 打开 `http://localhost:5173`，API 健康检查位于 `http://localhost:8000/health`。

生产流程不会在密钥缺失时使用假数据；任务会以明确错误结束。`fetch_page` 只允许公开 HTTP/HTTPS 地址，并逐次校验重定向目标以阻止 SSRF。

## 本地开发

```bash
cd backend
python -m venv .venv
pip install -e ".[test]"
uvicorn app.main:app --reload

cd ../frontend
npm install
npm run dev
```

本地 PostgreSQL 连接由根目录 `.env` 的 `DATABASE_URL` 指定。

## 测试与评测

```bash
cd backend && pytest
cd frontend && npm test && npm run build
python evals/run.py --dry-run
python evals/run.py --base-url http://localhost:8000
```

最后一条命令顺序运行 40 条固定评测任务，并生成 `evals/report.json` 和 `evals/report.md`。外部服务故障应结合任务事件中的错误码单独统计。

## 状态恢复

每个关键图节点完成后由官方 PostgreSQL checkpointer 保存状态。取消、进程异常或失败后，可通过页面的“恢复/重试”操作从同一 `thread_id` 继续；已进入 checkpoint 的工具结果不会重跑。任务事件按递增 ID 保存，SSE 重连通过 `Last-Event-ID` 去重。

## 限制

- 单用户本地 MVP，不含账号、RBAC、计费、RAG、OCR、知识图谱或远程代码执行。
- 进程内后台任务适用于单 API 实例；需要多实例吞吐时再接入任务队列。
- 外部页面只保留必要摘要、短引用和元数据，不长期保存全文。
- PDF 导出、多模型成本对比、MCP 配置和证据手动管理属于 P1，未纳入 MVP。
