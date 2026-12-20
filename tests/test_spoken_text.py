from backend.voice.speaking.spoken_text import spoken_form

import pytest

# Each reply as a model wrote it, and what the voice must be given
CASES = [
    ("Mia Torres is in with her email, mia@example.com.",
     "Mia Torres is in with her email, mia at example dot com."),
    ("To confirm: José O'Brien-Smith, email jose_obrien-smith at example dot co dot uk. Shall I save?",
     "To confirm: José O'Brien-Smith, email jose underscore obrien dash smith at example dot co dot uk. Shall I save?"),
    ("Saved with jeff.clay+crm@gmail.com",
     "Saved with jeff dot clay plus crm at gmail dot com"),
    ("Her email is mary-jane at example dot com.",
     "Her email is mary dash jane at example dot com."),
    ("Jeff's email is in: jeff dot clay at gmail dot com.",
     "Jeff's email is in: jeff dot clay at gmail dot com."),
    ("He's a well-known client. Shall I save it?",
     "He's a well-known client. Shall I save it?"),
    ("Born June fifteenth, two thousand two.",
     "Born June fifteenth, two thousand two."),
]


@pytest.mark.parametrize(("written", "spoken"), CASES)
def test_addresses_are_spoken_with_symbol_words(written: str, spoken: str):
    assert spoken_form(written) == spoken
