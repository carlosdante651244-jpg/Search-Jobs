from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.search_jobs.domain.entities.job_analysis import JobAnalysis
from src.search_jobs.domain.entities.suggestion import Suggestion
from src.search_jobs.domain.errors import InvalidTransitionError
from src.search_jobs.domain.value_objects.enums import SessionStatus


class CVSession(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    master_cv_id: UUID | None = None
    master_cv_version: int = 1
    company: str | None = None
    role_title: str | None = None
    job_description: str
    job_url: str | None = None
    status: SessionStatus = SessionStatus.DRAFT
    failed_step: str | None = None
    error_message: str | None = None
    retry_attempts: int = 0
    analysis: JobAnalysis | None = None
    score_before: int | None = None
    score_after: int | None = None
    suggestions: tuple[Suggestion, ...] = Field(default_factory=tuple)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def start_suggestions(self) -> "CVSession":
        allowed = {
            SessionStatus.ANALYZED,
            SessionStatus.AWAITING_APPROVAL,
            SessionStatus.SUGGESTION_FAILED,
        }
        if self.status not in allowed:
            raise InvalidTransitionError(
                f"Cannot start suggestions from session status {self.status.value}."
            )
        return self.model_copy(update={"status": SessionStatus.SUGGESTING})

    def await_approval(self) -> "CVSession":
        if self.status != SessionStatus.SUGGESTING:
            raise InvalidTransitionError(
                f"Cannot await approval from session status {self.status.value}."
            )
        return self.model_copy(update={"status": SessionStatus.AWAITING_APPROVAL})

    def fail_suggestions(self, error_message: str) -> "CVSession":
        if self.status != SessionStatus.SUGGESTING:
            raise InvalidTransitionError(
                f"Cannot fail suggestions from session status {self.status.value}."
            )
        return self.model_copy(
            update={
                "status": SessionStatus.SUGGESTION_FAILED,
                "failed_step": "AGENT_2_SUGGESTIONS",
                "error_message": error_message,
            }
        )
