from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


TaskStatus = Literal["created", "clarifying", "planning", "researching", "verifying", "replanning", "reporting", "completed", "failed", "cancelled", "paused"]


class TaskCreate(BaseModel):
    question: str = Field(min_length=10, max_length=2000)
    candidates: list[str] = Field(default_factory=list, max_length=8)
    hard_constraints: list[str] = Field(default_factory=list, max_length=10)
    comparison_dimensions: list[str] = Field(default_factory=list, max_length=10)
    time_range: str = "latest"

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("调研问题不能为空")
        return value.strip()


class ResearchBrief(BaseModel):
    question: str
    candidates: list[str] = Field(default_factory=list, max_length=8)
    hard_constraints: list[str] = Field(default_factory=list, max_length=10)
    soft_preferences: list[str] = Field(default_factory=list)
    comparison_dimensions: list[str] = Field(default_factory=list)
    time_range: str = "latest"
    language: str = "zh-CN"

    @model_validator(mode="after")
    def constraints_do_not_overlap(self):
        overlap = set(self.hard_constraints) & set(self.soft_preferences)
        if overlap:
            raise ValueError(f"约束不能同时为硬性和软性：{', '.join(overlap)}")
        return self


class UnderstandingOutput(BaseModel):
    brief: ResearchBrief
    clarification_questions: list[str] = Field(default_factory=list, max_length=3)


class ClarificationRequest(BaseModel):
    answers: list[str] = Field(min_length=1, max_length=3)


class ResearchSubtask(BaseModel):
    id: str
    title: str
    objective: str
    queries: list[str] = Field(min_length=1, max_length=3)
    preferred_sources: list[str] = Field(default_factory=list)
    covered_constraints: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    status: str = "pending"


class ResearchPlanOutput(BaseModel):
    subtasks: list[ResearchSubtask] = Field(min_length=2, max_length=5)


class EvidenceDraft(BaseModel):
    claim: str
    summary: str
    quote: str = Field(default="", max_length=500)
    url: str
    title: str
    published_at: str | None = None
    source_tier: int = Field(ge=1, le=4)
    candidate: str | None = None
    constraints: list[str] = Field(default_factory=list)


class EvidenceOutput(BaseModel):
    items: list[EvidenceDraft] = Field(default_factory=list)


class TaskRead(BaseModel):
    id: str
    title: str
    question: str
    options: dict
    status: TaskStatus
    report_markdown: str
    summary: str
    error: dict | None
    last_checkpoint: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    plan: dict | None = None
    evidence: list[dict] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ErrorResponse(BaseModel):
    code: str
    message: str
    retryable: bool = False
    details: dict = Field(default_factory=dict)
