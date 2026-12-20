from backend.agent.state import AgentState
from backend.espocrm.models import CONTACT_FIELDS
from backend.espocrm.models import FormState
from backend.espocrm.models import SavedRecord
from backend.server.card import make_card


def form_showing(**values: str) -> FormState:
    return FormState(
        values={
            name: values.get(name, "")
            for name in CONTACT_FIELDS
        },
        accounts=[],
        errors=[],
    )


def state_wanting(**values: str) -> AgentState:
    state = AgentState(form_open=True)
    state.draft.values.update(values)
    return state


def test_only_what_the_form_shows_is_ink():
    card = make_card(
        state_wanting(first_name="Priya", city="Austin"),
        form_showing(first_name="Priya"),
    )
    assert [(line.name, line.state) for line in card.lines] == [
        ("first_name", "ink"),
        ("city", "pencil"),
    ]


def test_a_change_keeps_the_old_value_until_it_is_typed():
    state = state_wanting(first_name="Pria")
    before = make_card(state, form_showing(first_name="Priya")).lines[0]
    after = make_card(state, form_showing(first_name="Pria")).lines[0]
    assert (before.state, before.value, before.old_value) == ("pencil", "Pria", "Priya")
    assert (after.state, after.old_value) == ("ink", None)


def test_nothing_is_ink_once_the_form_is_left():
    state = state_wanting(first_name="Priya")
    state.form_open = False
    assert make_card(state, form_showing(first_name="Priya")).lines[0].state == "pencil"


def test_a_phone_number_the_crm_spaced_out_still_counts():
    card = make_card(
        state_wanting(phone="+15125550147"),
        form_showing(phone="+1 512-555-0147"),
    )
    assert (card.lines[0].state, card.lines[0].value) == ("ink", "+1 512-555-0147")


def test_saved_only_with_a_record_and_until_the_next_contact():
    state = AgentState()
    assert make_card(state, None).saved is None
    state.saved_records.append(
        SavedRecord(
            url="https://demo.us.espocrm.com/#Contact/view/1",
            record_id="1",
            values={"name": "Pria Ramaswamy", "email": "", "address": "Austin\nTexas"},
        )
    )
    saved = make_card(state, form_showing())
    assert saved.saved.name == "Pria Ramaswamy"
    assert [line.value for line in saved.lines] == ["Pria Ramaswamy", "Austin Texas"]

    state.draft.values["first_name"] = "Jon"
    assert make_card(state, form_showing()).saved is None
