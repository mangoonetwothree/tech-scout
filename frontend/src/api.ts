import type { Task } from "@/types"

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { headers: { "Content-Type": "application/json", ...init?.headers }, ...init })
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: "请求失败" }))
    throw new Error(body.detail || body.message || `请求失败 (${response.status})`)
  }
  return response.json()
}

export const api = {
  create: (body: object) => request<Task>("/api/tasks", { method: "POST", body: JSON.stringify(body) }),
  list: (status = "") => request<Task[]>(`/api/tasks${status ? `?status=${status}` : ""}`),
  get: (id: string) => request<Task>(`/api/tasks/${id}`),
  action: (id: string, action: "start" | "cancel" | "resume" | "retry") => request(`/api/tasks/${id}/${action}`, { method: "POST" }),
  clarify: (id: string, answers: string[]) => request(`/api/tasks/${id}/clarify`, { method: "POST", body: JSON.stringify({ answers }) }),
}
