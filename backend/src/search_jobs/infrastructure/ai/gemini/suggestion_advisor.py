from pathlib import Path

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from src.search_jobs.domain.entities.job_analysis import JobAnalysis
from src.search_jobs.domain.entities.master_cv import MasterCV
from src.search_jobs.domain.entities.suggestion import Suggestion
from src.search_jobs.domain.value_objects.enums import SuggestionAction
from src.search_jobs.infrastructure.ai.gemini.client import (
    generate_content_with_retry,
    get_gemini_client,
)
from src.search_jobs.infrastructure.config import settings


class SuggestionDraft(BaseModel):
    action: SuggestionAction
    target_id: str
    section: str
    before: str | None = None
    after: str | None = None
    reason: str
    source_evidence_ids: list[str] = Field(default_factory=list)
    keywords_covered: list[str] = Field(default_factory=list)


class GeminiSuggestionAdvisor:
    def __init__(self, client: genai.Client | None = None) -> None:
        self.client = client or get_gemini_client()
        prompt_path = Path(__file__).parent / "prompts" / "suggestion_advisor.md"
        self.system_prompt = prompt_path.read_text(encoding="utf-8")

    def generate(
        self, cv: MasterCV, analysis: JobAnalysis, job_description: str
    ) -> list[Suggestion]:
        user_content = (
            "Generate evidence-grounded suggestions using the complete inputs below.\n\n"
            "=== CANDIDATE MASTER CV ===\n"
            f"{cv.model_dump_json(indent=2)}\n\n"
            "=== JOB ANALYSIS ===\n"
            f"{analysis.model_dump_json(indent=2)}\n\n"
            "=== TARGET JOB DESCRIPTION ===\n"
            f"{job_description}\n"
        )
        response = generate_content_with_retry(
            self.client,
            model=settings.GEMINI_MODEL,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=self.system_prompt,
                response_mime_type="application/json",
                response_schema=list[SuggestionDraft],
                temperature=0.4,
            ),
        )
        if not isinstance(response.parsed, list):
            raise ValueError("Gemini returned an empty or invalid Suggestions response.")

        drafts = [SuggestionDraft.model_validate(item) for item in response.parsed]
        return [
            Suggestion.from_advisor(
                action=draft.action,
                target_id=draft.target_id,
                section=draft.section,
                before=draft.before,
                after=draft.after,
                reason=draft.reason,
                source_evidence_ids=draft.source_evidence_ids,
                keywords_covered=draft.keywords_covered,
            )
            for draft in drafts
        ]
