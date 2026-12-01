from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from src.search_jobs.application.use_cases.sessions import (
    GenerateSuggestions,
    ReviewSuggestion,
)
from src.search_jobs.domain.entities.cv_session import CVSession
from src.search_jobs.domain.entities.job_analysis import JobAnalysis
from src.search_jobs.domain.entities.master_cv import (
    BulletPoint,
    ExperienceItem,
    MasterCV,
)
from src.search_jobs.domain.entities.suggestion import Suggestion
from src.search_jobs.domain.errors import InvalidTransitionError
from src.search_jobs.domain.services.evidence_validator import EvidenceValidator
from src.search_jobs.domain.value_objects.enums import (
    SessionStatus,
    SuggestionAction,
    SuggestionStatus,
)
from src.search_jobs.main import app


def sample_cv() -> MasterCV:
    return MasterCV(
        experience=[
            ExperienceItem(
                id="exp_1",
                company="Northwind",
                title="Software Engineer",
                start="2021",
                bullets=[BulletPoint(id="exp_1_b1", text="Built Python services.")],
            )
        ]
    )


def make_suggestion(
    action: SuggestionAction = SuggestionAction.REWRITE,
    evidence_ids: tuple[str, ...] = ("exp_1_b1",),
) -> Suggestion:
    return Suggestion(
        action=action,
        target_id="exp_1_b1",
        section="experience",
        before="Built Python services.",
        after="Developed Python services.",
        reason="Emphasizes relevant experience.",
        source_evidence_ids=evidence_ids,
        keywords_covered=("Python",),
    )


def test_evidence_validator_keeps_only_real_evidence_for_add_and_rewrite():
    cv = sample_cv()
    valid = make_suggestion(SuggestionAction.ADD)
    invalid = make_suggestion(
        SuggestionAction.REWRITE, evidence_ids=("exp_1_b1", "invented_id")
    )
    evidence_free_add = make_suggestion(SuggestionAction.ADD, evidence_ids=())
    remove_without_evidence = make_suggestion(
        SuggestionAction.REMOVE, evidence_ids=()
    )

    sanitized = EvidenceValidator.sanitize_suggestions(
        [valid, invalid, evidence_free_add, remove_without_evidence], cv
    )

    assert sanitized == [valid, remove_without_evidence]


def test_suggestion_session_transitions_reject_invalid_states():
    session = CVSession(
        id=uuid4(),
        master_cv_id=uuid4(),
        job_description="A sufficiently detailed job description.",
        status=SessionStatus.ANALYZED,
    )

    suggesting = session.start_suggestions()
    awaiting = suggesting.await_approval()

    assert suggesting.status == SessionStatus.SUGGESTING
    assert awaiting.status == SessionStatus.AWAITING_APPROVAL
    with pytest.raises(InvalidTransitionError):
        session.await_approval()
    with pytest.raises(InvalidTransitionError):
        awaiting.await_approval()


class FakeMasterCVRepository:
    def __init__(self, cv: MasterCV) -> None:
        self.cv = cv

    def get_by_id(self, cv_id: UUID):
        return cv_id, self.cv, 1, None


class FakeSessionRepository:
    def __init__(self, session: CVSession) -> None:
        self.session = session
        self.suggestions: dict[UUID, Suggestion] = {
            suggestion.id: suggestion for suggestion in session.suggestions
        }

    def get(self, session_id: UUID) -> CVSession | None:
        return self.session if self.session.id == session_id else None

    def update_status(self, session_id: UUID, status: str, failed_step=None, error_message=None):
        self.session = self.session.model_copy(
            update={
                "status": SessionStatus(status),
                "failed_step": failed_step,
                "error_message": error_message,
            }
        )
        return self.session

    def save_suggestions(self, session_id: UUID, suggestions: list[Suggestion]):
        self.suggestions.update({suggestion.id: suggestion for suggestion in suggestions})
        return suggestions

    def update_suggestion(
        self, session_id: UUID, suggestion_id: UUID, status: str, user_edit=None
    ):
        suggestion = self.suggestions[suggestion_id].model_copy(
            update={"status": SuggestionStatus(status), "user_edit": user_edit}
        )
        self.suggestions[suggestion_id] = suggestion
        return suggestion

    def approve_pending_suggestions(self, session_id: UUID):
        updated = []
        for suggestion_id, suggestion in self.suggestions.items():
            if suggestion.status == SuggestionStatus.PENDING:
                suggestion = suggestion.model_copy(
                    update={"status": SuggestionStatus.APPROVED}
                )
                self.suggestions[suggestion_id] = suggestion
                updated.append(suggestion)
        return updated


class FakeAdvisor:
    def __init__(self, suggestions: list[Suggestion]) -> None:
        self.suggestions = suggestions
        self.calls = 0

    def generate(self, cv: MasterCV, analysis: JobAnalysis, job_description: str):
        self.calls += 1
        return self.suggestions


def test_generate_suggestions_regenerates_once_if_all_evidence_is_invalid():
    session_id = uuid4()
    cv = sample_cv()
    session = CVSession(
        id=session_id,
        master_cv_id=uuid4(),
        job_description="A sufficiently detailed job description.",
        analysis=JobAnalysis(),
        status=SessionStatus.ANALYZED,
    )
    repository = FakeSessionRepository(session)
    advisor = FakeAdvisor([make_suggestion(evidence_ids=("missing",))])

    result = GenerateSuggestions(
        FakeMasterCVRepository(cv), repository, advisor
    ).execute(session_id)

    assert advisor.calls == 2
    assert result.status == SessionStatus.AWAITING_APPROVAL
    assert result.suggestions == ()


def test_generate_suggestions_marks_failure_after_advisor_error():
    session_id = uuid4()
    session = CVSession(
        id=session_id,
        master_cv_id=uuid4(),
        job_description="A sufficiently detailed job description.",
        analysis=JobAnalysis(),
        status=SessionStatus.ANALYZED,
    )
    repository = FakeSessionRepository(session)

    class FailedAdvisor:
        def generate(self, cv: MasterCV, analysis: JobAnalysis, job_description: str):
            raise RuntimeError("Advisor unavailable")

    with pytest.raises(RuntimeError, match="Advisor unavailable"):
        GenerateSuggestions(
            FakeMasterCVRepository(sample_cv()), repository, FailedAdvisor()
        ).execute(session_id)

    assert repository.session.status == SessionStatus.SUGGESTION_FAILED
    assert repository.session.failed_step == "AGENT_2_SUGGESTIONS"


def test_review_suggestion_edits_and_approves_all_pending_suggestions():
    session_id = uuid4()
    first = make_suggestion()
    second = make_suggestion(SuggestionAction.ADD)
    third = make_suggestion(SuggestionAction.REORDER)
    session = CVSession(
        id=session_id,
        master_cv_id=uuid4(),
        job_description="A sufficiently detailed job description.",
        status=SessionStatus.AWAITING_APPROVAL,
        suggestions=(first, second, third),
    )
    repository = FakeSessionRepository(session)
    use_case = ReviewSuggestion(repository)

    edited = use_case.execute(session_id, first.id, "EDIT", "A truthful edited sentence.")
    rejected = use_case.execute(session_id, second.id, "REJECT")
    approved = use_case.execute(session_id, None, "APPROVE_ALL")

    assert isinstance(edited, Suggestion)
    assert edited.status == SuggestionStatus.EDITED
    assert edited.user_edit == "A truthful edited sentence."
    assert isinstance(rejected, Suggestion)
    assert rejected.status == SuggestionStatus.REJECTED
    assert isinstance(approved, list)
    assert len(approved) == 1
    assert approved[0].id == third.id
    assert approved[0].status == SuggestionStatus.APPROVED


def test_review_suggestion_requires_text_for_inline_edit():
    session_id = uuid4()
    suggestion = make_suggestion()
    repository = FakeSessionRepository(
        CVSession(
            id=session_id,
            master_cv_id=uuid4(),
            job_description="A sufficiently detailed job description.",
            status=SessionStatus.AWAITING_APPROVAL,
            suggestions=(suggestion,),
        )
    )

    with pytest.raises(ValueError, match="cannot be empty"):
        ReviewSuggestion(repository).execute(session_id, suggestion.id, "EDIT", "  ")


def test_suggest_route_returns_rfc7807_for_invalid_session_id():
    response = TestClient(app).post("/api/v1/sessions/not-a-uuid/suggest")

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["status"] == 422
