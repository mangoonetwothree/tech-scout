# ADR 0001：单 Supervisor 状态图

状态：已采纳

TechScout MVP 使用一个 LangGraph `StateGraph` 串联理解、规划、并发研究、证据提取、验证、重规划和报告节点。无依赖子任务在研究节点内按配置并发执行，不创建固定角色或单实现接口。PostgreSQL 同时保存业务状态、可重放事件和官方 LangGraph checkpoint。

这样满足恢复与可追溯要求，同时避免多 Agent 角色系统和重复持久化抽象。达到多进程调度或独立 worker 的明确吞吐需求后，再引入任务队列。

