from pydantic import BaseModel
from pydantic import Field

from backend.espocrm.models import CONTACT_FIELDS
from backend.espocrm.models import DuplicateMatch
from backend.espocrm.models import FormState
from backend.espocrm.models import SavedRecord

REQUIRED_FIELDS = ["last_name"]


def empty_values() -> dict[str, str]:
    return {
        name: ""
        for name in CONTACT_FIELDS
    }


class ContactDraft(BaseModel):
    """
    What the user has asked for, kept apart from the page. A correction
    changes the draft first, and the form is then made to match it, so the
    screen is never the only record of what the user said.
    """
    values: dict[str, str] = Field(default_factory=empty_values)
    account: str = ""

    def filled(self) -> dict[str, str]:
        return {
            name: value
            for name, value in self.values.items()
            if value
        }


class Confirmation(BaseModel):
    """
    The details the user was asked to approve, and when. Save compares the
    current draft to this, so a correction after the question needs a new yes.
    """
    draft: ContactDraft
    user_turn: int


class PendingDuplicate(BaseModel):
    matches: list[DuplicateMatch]
    user_turn: int


class AgentState(BaseModel):
    draft: ContactDraft = Field(default_factory=ContactDraft)
    form_open: bool = False
    # The caller asked for something new while the form was being filled, so
    # some of the draft may not be on it yet
    form_behind: bool = False
    user_turn: int = 0
    confirmation: Confirmation | None = None
    pending_duplicate: PendingDuplicate | None = None
    saved_records: list[SavedRecord] = Field(default_factory=list)
    # A contact saved on this call that the user is correcting. The draft
    # then holds that record's values, and saving updates it in place.
    editing_record: SavedRecord | None = None

    def read_back_answered(self) -> bool:
        """
        The caller has answered the read-back, and the answer is being worked
        on. If it was a yes, the next thing is the click on Save.
        """
        return self.confirmation is not None and self.confirmation.user_turn < self.user_turn

    def start_next_contact(self) -> None:
        self.draft = ContactDraft()
        self.form_open = False
        self.form_behind = False
        self.confirmation = None
        self.pending_duplicate = None
        self.editing_record = None


def form_differences(draft: ContactDraft, form: FormState) -> list[str]:
    """
    EspoCRM can reformat what was typed, so the agent learns about any field
    where the page no longer shows what the user asked for
    """
    differences = [
        name
        for name, value in draft.values.items()
        if form.values.get(name, "").strip() != value.strip()
    ]
    form_account = form.accounts[0] if form.accounts else ""
    if form_account != draft.account:
        differences.append("account")

    return differences


def missing_required(draft: ContactDraft) -> list[str]:
    return [
        name
        for name in REQUIRED_FIELDS
        if not draft.values[name]
    ]
