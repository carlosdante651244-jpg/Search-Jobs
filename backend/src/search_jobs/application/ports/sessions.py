from typing import Protocol
from uuid import UUID

from src.search_jobs.domain.entities.cv_session import CVSession
from src.search_jobs.domain.entities.job_analysis import JobAnalysis
from src.search_jobs.domain.entities.master_cv import MasterCV
from src.search_jobs.domain.entities.suggestion import Suggestion


class JobAnalyzer(Protocol):
    def analyze(self, cv: MasterCV, job_description: str) -> JobAnalysis: ...


class SuggestionAdvisor(Protocol):
    def generate(
        self, cv: MasterCV, analysis: JobAnalysis, job_description: str
    ) -> list[Suggestion]: ...


class CVSessionRepository(Protocol):
    def create(
        self,
        master_cv_id: UUID,
        master_cv_version: int,
        job_description: str,
        company: str | None = None,
        role_title: str | None = None,
        job_url: str | None = None,
    ) -> CVSession: ...

    def get(self, session_id: UUID) -> CVSession | None: ...

    def update_analysis(
        self,
        session_id: UUID,
        analysis: JobAnalysis,
        score_before: int,
        company: str | None = None,
        role_title: str | None = None,
        status: str = "ANALYZED",
    ) -> CVSession: ...

    def update_status(
        self,
        session_id: UUID,
        status: str,
        failed_step: str | None = None,
        error_message: str | None = None,
    ) -> CVSession: ...

    def list_all(self, limit: int = 50) -> list[CVSession]: ...

    def save_suggestions(
        self, session_id: UUID, suggestions: list[Suggestion]
    ) -> list[Suggestion]: ...

    def update_suggestion(
        self,
        session_id: UUID,
        suggestion_id: UUID,
        status: str,
        user_edit: str | None = None,
    ) -> Suggestion: ...

    def approve_pending_suggestions(self, session_id: UUID) -> list[Suggestion]: ...

