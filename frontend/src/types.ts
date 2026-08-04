export type TaskStatus = "created" | "clarifying" | "planning" | "researching" | "verifying" | "replanning" | "reporting" | "completed" | "failed" | "cancelled" | "paused"

export interface Evidence {
  id: string
  claim: string
  summary: string
  quote: string
  url: string
  title: string
  source_tier: number
  candidate?: string
  retrieved_at?: string
}

export interface Subtask {
  id: string
  title: string
  objective: string
  status: string
  covered_constraints: string[]
}

export interface Task {
  id: string
  title: string
  question: string
  options: { candidates?: string[]; hard_constraints?: string[]; comparison_dimensions?: string[]; time_range?: string; clarification_questions?: string[] }
  status: TaskStatus
  report_markdown: string
  summary: string
  error?: { code: string; message: string; retryable: boolean }
  last_checkpoint?: string
  created_at: string
  updated_at: string
  completed_at?: string
  plan?: { subtasks: Subtask[] }
  evidence: Evidence[]
}

export interface TimelineEvent {
  id: number
  type: string
  data: Record<string, unknown>
  at: Date
}
