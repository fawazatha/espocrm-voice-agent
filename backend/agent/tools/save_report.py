from typing import Literal

from pydantic import BaseModel
from pydantic import Field

from backend.agent.state import PendingDuplicate
from backend.agent.tools.context import ToolContext
from backend.espocrm.models import DuplicateMatch
from backend.espocrm.models import SavedRecord
from backend.espocrm.models import SaveOutcome


class SaveReport(BaseModel):
    status: Literal["saved", "invalid", "duplicate", "cancelled", "blocked"]
    blocked_because: str | None = None
    saved_record: SavedRecord | None = None
    record_differs_from_request: list[str] = Field(default_factory=list)
    page_errors: list[str] = Field(default_factory=list)
    possible_duplicates: list[DuplicateMatch] = Field(default_factory=list)


def record_differences(context: ToolContext, record: SavedRecord) -> list[str]:
    """
    The saved record is read back from its own page, so any field EspoCRM
    changed on the way is caught before the agent says it was saved right
    """
    state = context.state
    draft = state.confirmation.draft if state.confirmation else state.draft
    expected_name = " ".join(
        part
        for part in [draft.values["first_name"], draft.values["last_name"]]
        if part
    )
    differences = []
    if record.values["name"] != expected_name:
        differences.append("name")

    if record.values["email"].casefold() != draft.values["email"].casefold():
        differences.append("email")

    if record.values["accounts"] != draft.account:
        differences.append("account")

    return differences


def report_outcome(context: ToolContext, outcome: SaveOutcome) -> SaveReport:
    state = context.state
    if outcome.status == "saved":
        differences = record_differences(context, outcome.record)
        # A corrected contact is the same record, so it replaces its old entry
        state.saved_records = [
            record
            for record in state.saved_records
            if record.record_id != outcome.record.record_id
        ]
        state.saved_records.append(outcome.record)
        state.start_next_contact()
        return SaveReport(
            status="saved",
            saved_record=outcome.record,
            record_differs_from_request=differences,
        )

    if outcome.status == "duplicate":
        state.pending_duplicate = PendingDuplicate(
            matches=outcome.duplicates,
            user_turn=state.user_turn,
        )
        return SaveReport(
            status="duplicate",
            possible_duplicates=outcome.duplicates,
        )

    return SaveReport(
        status=outcome.status,
        page_errors=outcome.errors,
    )
