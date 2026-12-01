from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from src.search_jobs.application.use_cases.sessions import (
    AnalyzeJobUseCase,
    GenerateSuggestions,
    GetSessionUseCase,
    ReviewSuggestion,
)
from src.search_jobs.domain.errors import InvalidTransitionError
from src.search_jobs.infrastructure.ai.gemini.job_analyzer import GeminiJobAnalyzer
from src.search_jobs.infrastructure.ai.gemini.suggestion_advisor import (
    GeminiSuggestionAdvisor,
)
from src.search_jobs.infrastructure.persistence.database import get_session
from src.search_jobs.infrastructure.persistence.repositories.master_cv import (
    SqlMasterCVRepository,
)
from src.search_jobs.infrastructure.persistence.repositories.sessions import (
    SqlCVSessionRepository,
)
from src.search_jobs.presentation.api.v1.schemas.sessions import (
    AnalyzeJobRequest,
    CVSessionResponse,
    ReviewSuggestionRequest,
    SuggestionResponse,
)

router = APIRouter(prefix="/sessions", tags=["Sessions"])


@router.post("/analyze", response_model=CVSessionResponse)
def analyze_job(request: AnalyzeJobRequest, db: Session = Depends(get_session)):  # noqa: B008
    try:
        master_cv_repo = SqlMasterCVRepository(db)
        session_repo = SqlCVSessionRepository(db)
        job_analyzer = GeminiJobAnalyzer()

        use_case = AnalyzeJobUseCase(
            master_cv_repo=master_cv_repo,
            session_repo=session_repo,
            job_analyzer=job_analyzer,
        )

        session_model, _ = use_case.execute(
            master_cv_id=request.master_cv_id,
            job_description=request.job_description,
            job_url=request.job_url,
        )
        return session_model

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(exc)}",
        ) from exc


@router.get("/{session_id}", response_model=CVSessionResponse)
def get_session_by_id(session_id: UUID, db: Session = Depends(get_session)):  # noqa: B008
    try:
        session_repo = SqlCVSessionRepository(db)
        use_case = GetSessionUseCase(session_repo)
        return use_case.execute(session_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post("/{session_id}/suggest", response_model=CVSessionResponse)
def generate_suggestions(session_id: UUID, db: Session = Depends(get_session)):  # noqa: B008
    try:
        return GenerateSuggestions(
            master_cv_repo=SqlMasterCVRepository(db),
            session_repo=SqlCVSessionRepository(db),
            advisor=GeminiSuggestionAdvisor(),
        ).execute(session_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail="The suggestion advisor could not complete the request."
        ) from exc


@router.patch(
    "/{session_id}/suggestions/{suggestion_id}",
    response_model=SuggestionResponse,
)
def review_suggestion(
    session_id: UUID,
    suggestion_id: UUID,
    request: ReviewSuggestionRequest,
    db: Session = Depends(get_session),  # noqa: B008
):
    try:
        result = ReviewSuggestion(SqlCVSessionRepository(db)).execute(
            session_id=session_id,
            suggestion_id=suggestion_id,
            action=request.action,
            user_edit=request.user_edit,
        )
        if isinstance(result, list):
            raise RuntimeError("Single-suggestion review returned a collection.")
        return result
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/{session_id}/suggestions/approve-all",
    response_model=list[SuggestionResponse],
)
def approve_all_suggestions(  # noqa: B008
    session_id: UUID, db: Session = Depends(get_session)  # noqa: B008
):
    try:
        result = ReviewSuggestion(SqlCVSessionRepository(db)).execute(
            session_id=session_id,
            suggestion_id=None,
            action="APPROVE_ALL",
        )
        if not isinstance(result, list):
            raise RuntimeError("Approve all did not return a collection.")
        return result
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("", response_model=list[CVSessionResponse])
def list_sessions(limit: int = 20, db: Session = Depends(get_session)):  # noqa: B008
    session_repo = SqlCVSessionRepository(db)
    return session_repo.list_all(limit=limit)

