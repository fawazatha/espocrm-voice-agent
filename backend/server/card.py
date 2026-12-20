from backend.agent.state import AgentState
from backend.espocrm.models import FormState
from backend.espocrm.models import SavedRecord
from backend.server.events import CardEvent
from backend.server.events import CardLine
from backend.server.events import SavedContact

import re

FIELD_LABELS = {
    "first_name": "First name",
    "last_name": "Last name",
    "email": "Email",
    "phone": "Phone",
    "street": "Street",
    "city": "City",
    "state": "State",
    "postal_code": "Postal code",
    "country": "Country",
    "birthday": "Birthday",
    "description": "Notes",
}

RECORD_LABELS = {
    "name": "Name",
    "email": "Email",
    "phone": "Phone",
    "accounts": "Company",
    "address": "Address",
    "birthday": "Birthday",
    "description": "Notes",
}


def same_value(name: str, wanted: str, shown: str) -> bool:
    """
    EspoCRM may put spaces and dashes into a phone number, which does not
    make it a different number
    """
    if name == "phone":
        return re.sub(r"\D", "", wanted) == re.sub(r"\D", "", shown)

    return wanted.strip() == shown.strip()


def card_line(name: str, label: str, wanted: str, shown: str) -> CardLine:
    if same_value(name, wanted, shown):
        return CardLine(
            name=name,
            label=label,
            value=shown,
            state="ink",
        )

    return CardLine(
        name=name,
        label=label,
        value=wanted,
        state="pencil",
        old_value=shown or None,
    )


def draft_lines(state: AgentState, form: FormState | None) -> list[CardLine]:
    """
    Ink only for what the open form was seen to show. Everything else the
    caller gave is still pencil.
    """
    on_screen = form if state.form_open else None
    lines = []
    for name, label in FIELD_LABELS.items():
        wanted = state.draft.values[name]
        if not wanted:
            continue

        shown = on_screen.values.get(name, "") if on_screen else ""
        lines.append(card_line(name, label, wanted, shown))

    if state.draft.account:
        shown = on_screen.accounts[0] if on_screen and on_screen.accounts else ""
        lines.append(card_line("account", "Company", state.draft.account, shown))

    return lines


def saved_card(record: SavedRecord) -> CardEvent:
    """
    The saved card shows the record as it was read from its own page
    """
    return CardEvent(
        lines=[
            CardLine(
                name=name,
                label=label,
                value=" ".join(record.values[name].split()),
                state="ink",
            )
            for name, label in RECORD_LABELS.items()
            if record.values.get(name)
        ],
        saved=SavedContact(
            name=record.values["name"],
            url=record.url,
        ),
    )


def make_card(state: AgentState, form: FormState | None) -> CardEvent:
    lines = draft_lines(state, form)
    if not lines and state.saved_records and not state.form_open:
        return saved_card(state.saved_records[-1])

    return CardEvent(lines=lines)
