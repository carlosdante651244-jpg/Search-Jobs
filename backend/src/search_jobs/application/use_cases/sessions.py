from uuid import UUID

from src.search_jobs.application.ports.master_cv import MasterCVRepository
from src.search_jobs.application.ports.sessions import (
    CVSessionRepository,
    JobAnalyzer,
    SuggestionAdvisor,
)
from src.search_jobs.domain.entities.cv_session import CVSession
from src.search_jobs.domain.entities.job_analysis import JobAnalysis
from src.search_jobs.domain.entities.suggestion import Suggestion
from src.search_jobs.domain.errors import InvalidTransitionError
from src.search_jobs.domain.services.evidence_validator import EvidenceValidator
from src.search_jobs.domain.value_objects.enums import SuggestionStatus


class AnalyzeJobUseCase:
    def __init__(
        self,
        master_cv_repo: MasterCVRepository,
        session_repo: CVSessionRepository,
        job_analyzer: JobAnalyzer,
    ) -> None:
        self.master_cv_repo = master_cv_repo
        self.session_repo = session_repo
        self.job_analyzer = job_analyzer

    def execute(
        self,
        master_cv_id: UUID,
        job_description: str,
        job_url: str | None = None,
    ) -> tuple[CVSession, JobAnalysis]:
        # 1. Fetch target Master CV
        cv_record = self.master_cv_repo.get_by_id(master_cv_id)
        if cv_record is None:
            raise LookupError(f"Master CV with ID {master_cv_id} not found.")

        _, cv, cv_version, _ = cv_record

        # 2. Create draft session in database
        session = self.session_repo.create(
            master_cv_id=master_cv_id,
            master_cv_version=cv_version,
            job_description=job_description,
            job_url=job_url,
        )

        try:
            # 3. Execute Agent 1 Analysis with deterministic validation & scoring
            analysis = self.job_analyzer.analyze(cv=cv, job_description=job_description)

            # 4. Save analysis results to session
            updated_session = self.session_repo.update_analysis(
                session_id=session.id,
                analysis=analysis,
                score_before=analysis.match_score,
                company=analysis.company or None,
                role_title=analysis.job_title or None,
                status="ANALYZED",
            )
            return updated_session, analysis

        except Exception as exc:
            self.session_repo.update_status(
                session_id=session.id,
                status="ANALYSIS_FAILED",
                failed_step="AGENT_1_ANALYSIS",
                error_message=str(exc),
            )
            raise exc


class GetSessionUseCase:
    def __init__(self, session_repo: CVSessionRepository) -> None:
        self.session_repo = session_repo

    def execute(self, session_id: UUID) -> CVSession:
        session = self.session_repo.get(session_id)
        if session is None:
            raise LookupError(f"Session with ID {session_id} not found.")
        return session


class GenerateSuggestions:
    def __init__(
        self,
        master_cv_repo: MasterCVRepository,
        session_repo: CVSessionRepository,
        advisor: SuggestionAdvisor,
    ) -> None:
        self.master_cv_repo = master_cv_repo
        self.session_repo = session_repo
        self.advisor = advisor

    def execute(self, session_id: UUID) -> CVSession:
        session = self.session_repo.get(session_id)
        if session is None:
            raise LookupError(f"Session with ID {session_id} not found.")
        if session.master_cv_id is None:
            raise LookupError("The session has no Master CV.")
        if session.analysis is None:
            raise InvalidTransitionError("Suggestions require a completed job analysis.")

        cv_record = self.master_cv_repo.get_by_id(session.master_cv_id)
        if cv_record is None:
            raise LookupError(f"Master CV with ID {session.master_cv_id} not found.")
        _, cv, _, _ = cv_record

        starting_session = session.start_suggestions()
        self.session_repo.update_status(
            session_id=session_id,
            status=starting_session.status.value,
            failed_step=None,
            error_message=None,
        )

        try:
            valid_suggestions: list[Suggestion] = []
            for attempt in range(2):
                proposed = self.advisor.generate(
                    cv=cv,
                    analysis=session.analysis,
                    job_description=session.job_description,
                )
                valid_suggestions = EvidenceValidator.sanitize_suggestions(proposed, cv)
                if valid_suggestions or not proposed or attempt == 1:
                    break

            saved_suggestions = self.session_repo.save_suggestions(
                session_id, valid_suggestions
            )
            awaiting_approval = starting_session.await_approval()
            updated_session = self.session_repo.update_status(
                session_id=session_id,
                status=awaiting_approval.status.value,
                failed_step=None,
                error_message=None,
            )
            return updated_session.model_copy(update={"suggestions": tuple(saved_suggestions)})
        except Exception as exc:
            failed_session = starting_session.fail_suggestions(str(exc))
            self.session_repo.update_status(
                session_id=session_id,
                status=failed_session.status.value,
                failed_step=failed_session.failed_step,
                error_message=failed_session.error_message,
            )
            raise


class ReviewSuggestion:
    def __init__(self, session_repo: CVSessionRepository) -> None:
        self.session_repo = session_repo

    def execute(
        self,
        session_id: UUID,
        suggestion_id: UUID | None,
        action: str,
        user_edit: str | None = None,
    ) -> Suggestion | list[Suggestion]:
        session = self.session_repo.get(session_id)
        if session is None:
            raise LookupError(f"Session with ID {session_id} not found.")
        if session.status.value != "AWAITING_APPROVAL":
            raise InvalidTransitionError(
                "Suggestions can only be reviewed while the session awaits approval."
            )

        if action == "APPROVE_ALL":
            return self.session_repo.approve_pending_suggestions(session_id)
        if suggestion_id is None:
            raise ValueError("A suggestion ID is required for this review action.")

        status_by_action = {
            "APPROVE": SuggestionStatus.APPROVED,
            "REJECT": SuggestionStatus.REJECTED,
            "EDIT": SuggestionStatus.EDITED,
        }
        new_status = status_by_action.get(action)
        if new_status is None:
            raise ValueError(f"Unsupported suggestion action: {action}.")
        if new_status == SuggestionStatus.EDITED and not (user_edit and user_edit.strip()):
            raise ValueError("Edited suggestion text cannot be empty.")

        return self.session_repo.update_suggestion(
            session_id=session_id,
            suggestion_id=suggestion_id,
            status=new_status.value,
            user_edit=user_edit.strip() if user_edit else None,
        )

