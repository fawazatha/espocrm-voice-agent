from backend.agent.plain_words import plain_words

import pytest

# Each reply as a model wrote it, and what the caller sees and hears
CASES = [
    # From a recorded call
    ("I didn't save Marina anywhere; I'm holding her details.",
     "I didn't save Marina anywhere. I'm holding her details."),
    ("Sure — what's her last name?", "Sure, what's her last name?"),
    ("Got it—one moment.", "Got it, one moment."),
    ("That's in - anything else?", "That's in, anything else?"),
    ("They're open 9–5.", "They're open 9 to 5."),
    ("One moment —", "One moment"),
    # Left alone
    ("Mary-Jane O'Brien-Smith is in. Is that right?", "Mary-Jane O'Brien-Smith is in. Is that right?"),
    ("It's mary-jane_smith@example.com.", "It's mary-jane_smith@example.com."),
    ("Her number is 512-555-0147.", "Her number is 512-555-0147."),
    ("Just to confirm: Mia Torres. Save it?", "Just to confirm: Mia Torres. Save it?"),
    ("", ""),
]


@pytest.mark.parametrize(("written", "plain"), CASES)
def test_replies_use_the_punctuation_of_talk(written: str, plain: str):
    assert plain_words(written) == plain
