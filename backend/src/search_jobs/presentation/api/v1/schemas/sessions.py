from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.search_jobs.domain.entities.job_analysis import JobAnalysis
from src.search_jobs.domain.value_objects.enums import SuggestionAction, SuggestionStatus


class AnalyzeJobRequest(BaseModel):
    master_cv_id: UUID
    job_description: str = Field(..., min_length=20)
    job_url: str | None = None


class SuggestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    action: SuggestionAction
    target_id: str
    section: str
    before: str | None = None
    after: str | None = None
    reason: str
    source_evidence_ids: list[str]
    keywords_covered: list[str]
    status: SuggestionStatus
    user_edit: str | None = None


class ReviewSuggestionRequest(BaseModel):
    action: Literal["APPROVE", "REJECT", "EDIT"]
    user_edit: str | None = None


class CVSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    master_cv_id: UUID | None = None
    master_cv_version: int = 1
    company: str | None = None
    role_title: str | None = None
    job_description: str
    job_url: str | None = None
    status: str
    failed_step: str | None = None
    error_message: str | None = None
    analysis: JobAnalysis | None = None
    suggestions: list[SuggestionResponse] = Field(default_factory=list)
    score_before: int | None = None
    score_after: int | None = None
    created_at: datetime
    updated_at: datetime

