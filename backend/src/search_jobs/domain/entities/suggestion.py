from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from src.search_jobs.domain.value_objects.enums import SuggestionAction, SuggestionStatus


class Suggestion(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    action: SuggestionAction
    target_id: str
    section: str
    before: str | None = None
    after: str | None = None
    reason: str
    source_evidence_ids: tuple[str, ...] = ()
    keywords_covered: tuple[str, ...] = ()
    status: SuggestionStatus = SuggestionStatus.PENDING
    user_edit: str | None = None

    @classmethod
    def from_advisor(
        cls,
        *,
        action: SuggestionAction,
        target_id: str,
        section: str,
        before: str | None,
        after: str | None,
        reason: str,
        source_evidence_ids: list[str],
        keywords_covered: list[str],
    ) -> "Suggestion":
        return cls(
            action=action,
            target_id=target_id,
            section=section,
            before=before,
            after=after,
            reason=reason,
            source_evidence_ids=tuple(source_evidence_ids),
            keywords_covered=tuple(keywords_covered),
        )
