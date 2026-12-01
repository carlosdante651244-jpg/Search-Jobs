from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import text
from sqlmodel import Session, select

from src.search_jobs.domain.entities.cv_session import CVSession
from src.search_jobs.domain.entities.job_analysis import JobAnalysis
from src.search_jobs.domain.entities.suggestion import Suggestion
from src.search_jobs.domain.value_objects.enums import (
    SessionStatus,
    SuggestionAction,
    SuggestionStatus,
)
from src.search_jobs.infrastructure.persistence.models.tables import (
    CVSessionModel,
    SuggestionModel,
)


class SqlCVSessionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def _to_suggestion(model: SuggestionModel) -> Suggestion:
        return Suggestion(
            id=model.id,
            action=SuggestionAction(model.action),
            target_id=model.target_id,
            section=model.section,
            before=model.before_text,
            after=model.after_text,
            reason=model.reason,
            source_evidence_ids=tuple(model.source_evidence_ids),
            keywords_covered=tuple(model.keywords_covered),
            status=SuggestionStatus(model.status),
            user_edit=model.user_edit,
        )

    @staticmethod
    def _to_domain(model: CVSessionModel, suggestions: tuple[Suggestion, ...] = ()) -> CVSession:
        stored_status = (
            "ANALYSIS_FAILED" if model.status == "FAILED" else model.status
        )
        return CVSession(
            id=model.id,
            master_cv_id=model.master_cv_id,
            master_cv_version=model.master_cv_version,
            company=model.company,
            role_title=model.role_title,
            job_description=model.job_description,
            job_url=model.job_url,
            status=SessionStatus(stored_status),
            failed_step=model.failed_step,
            error_message=model.error_message,
            retry_attempts=model.retry_attempts,
            analysis=JobAnalysis.model_validate(model.analysis) if model.analysis else None,
            score_before=model.score_before,
            score_after=model.score_after,
            suggestions=suggestions,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def create(
        self,
        master_cv_id: UUID,
        master_cv_version: int,
        job_description: str,
        company: str | None = None,
        role_title: str | None = None,
        job_url: str | None = None,
    ) -> CVSession:
        model = CVSessionModel(
            master_cv_id=master_cv_id,
            master_cv_version=master_cv_version,
            company=company,
            role_title=role_title,
            job_description=job_description,
            job_url=job_url,
            status="DRAFT",
        )
        self.session.add(model)
        self.session.commit()
        self.session.refresh(model)
        return self._to_domain(model)

    def get(self, session_id: UUID) -> CVSession | None:
        model = self.session.get(CVSessionModel, session_id)
        if model is None:
            return None
        return self._to_domain(model, tuple(self.get_suggestions(session_id)))

    def update_analysis(
        self,
        session_id: UUID,
        analysis: JobAnalysis,
        score_before: int,
        company: str | None = None,
        role_title: str | None = None,
        status: str = "ANALYZED",
    ) -> CVSession:
        model = self.session.get(CVSessionModel, session_id)
        if model is None:
            raise LookupError(f"CVSession with ID {session_id} not found.")

        model.analysis = analysis.model_dump(mode="json")
        model.score_before = score_before
        if company:
            model.company = company
        if role_title:
            model.role_title = role_title
        model.status = status
        model.updated_at = datetime.now(timezone.utc)

        self.session.add(model)
        self.session.commit()
        self.session.refresh(model)
        return self._to_domain(model)

    def update_status(
        self,
        session_id: UUID,
        status: str,
        failed_step: str | None = None,
        error_message: str | None = None,
    ) -> CVSession:
        model = self.session.get(CVSessionModel, session_id)
        if model is None:
            raise LookupError(f"CVSession with ID {session_id} not found.")

        model.status = status
        if failed_step is not None:
            model.failed_step = failed_step
        if error_message is not None:
            model.error_message = error_message
        if status in {"SUGGESTING", "AWAITING_APPROVAL"}:
            model.failed_step = None
            model.error_message = None
        model.updated_at = datetime.now(timezone.utc)

        self.session.add(model)
        self.session.commit()
        self.session.refresh(model)
        return self._to_domain(model)

    def list_all(self, limit: int = 50) -> list[CVSession]:
        statement = (
            select(CVSessionModel)
            .order_by(text("created_at DESC"))
            .limit(limit)
        )
        return [self._to_domain(model) for model in self.session.exec(statement).all()]

    def get_suggestions(self, session_id: UUID) -> list[Suggestion]:
        statement = (
            select(SuggestionModel)
            .where(SuggestionModel.session_id == session_id)
        )
        return [
            self._to_suggestion(model)
            for model in sorted(
                self.session.exec(statement).all(), key=lambda item: item.created_at
            )
        ]

    def save_suggestions(
        self, session_id: UUID, suggestions: list[Suggestion]
    ) -> list[Suggestion]:
        models = [
            SuggestionModel(
                id=suggestion.id,
                session_id=session_id,
                action=suggestion.action.value,
                section=suggestion.section,
                target_id=suggestion.target_id,
                before_text=suggestion.before,
                after_text=suggestion.after,
                reason=suggestion.reason,
                source_evidence_ids=list(suggestion.source_evidence_ids),
                keywords_covered=list(suggestion.keywords_covered),
                status=suggestion.status.value,
            )
            for suggestion in suggestions
        ]
        self.session.add_all(models)
        self.session.commit()
        for model in models:
            self.session.refresh(model)
        return [self._to_suggestion(model) for model in models]

    def update_suggestion(
        self,
        session_id: UUID,
        suggestion_id: UUID,
        status: str,
        user_edit: str | None = None,
    ) -> Suggestion:
        statement = select(SuggestionModel).where(
            SuggestionModel.id == suggestion_id,
            SuggestionModel.session_id == session_id,
        )
        model = self.session.exec(statement).first()
        if model is None:
            raise LookupError(f"Suggestion with ID {suggestion_id} not found.")
        model.status = status
        model.user_edit = user_edit
        model.updated_at = datetime.now(timezone.utc)
        self.session.add(model)
        self.session.commit()
        self.session.refresh(model)
        return self._to_suggestion(model)

    def approve_pending_suggestions(self, session_id: UUID) -> list[Suggestion]:
        statement = select(SuggestionModel).where(
            SuggestionModel.session_id == session_id,
            SuggestionModel.status == "PENDING",
        )
        models = list(self.session.exec(statement).all())
        now = datetime.now(timezone.utc)
        for model in models:
            model.status = "APPROVED"
            model.updated_at = now
            self.session.add(model)
        self.session.commit()
        for model in models:
            self.session.refresh(model)
        return [self._to_suggestion(model) for model in models]

