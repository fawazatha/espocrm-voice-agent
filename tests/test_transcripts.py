from backend.voice.hearing.transcripts import continued
from backend.voice.hearing.transcripts import with_spelled_words

import pytest

# What Flux heard, and what the models are given
CASES = [
    # From recorded calls
    ("Actually, her last name is spelled w o l k o w.", "Actually, her last name is spelled Wolkow."),
    ("Her last name is spelled c h a n.", "Her last name is spelled Chan."),
    ("The first name is spelled P R I A.", "The first name is spelled Pria."),
    # Other ways to spell
    ("It's W-O-L-K-O-W.", "It's Wolkow."),
    ("It's w, o, l, k, o, w, thanks.", "It's Wolkow, thanks."),
    ("It's W.O.L.K.O.W.", "It's Wolkow."),
    ("Her name is a double n a.", "Her name is Anna."),
    ("That's w i double l i a m.", "That's William."),
    ("f a l k o v as in Victor", "Falkov"),
    ("It's m as in Mary, a, r, i.", "It's Mari."),
    ("Her email is marina dot v o l k o v at example dot com.", "Her email is marina dot Volkov at example dot com."),
    ("ł u k a s z", "Łukasz"),
    ("J o n, no h.", "Jon, no h."),
    # The sentence goes on after the last letter
    ("It's c h a n. I want to save it.", "It's Chan. I want to save it."),
    ("It's c h a n I think.", "It's Chan I think."),
    # Nothing is being spelled
    ("His name is T J Smith.", "His name is T J Smith."),
    ("I want a contact.", "I want a contact."),
    ("Is it a, I mean, the first one?", "Is it a, I mean, the first one?"),
    ("Can I add a phone number for her?", "Can I add a phone number for her?"),
    ("Her number is 5 1 2 5 5 5 0 1 4 7.", "Her number is 5 1 2 5 5 5 0 1 4 7."),
    ("It's a double room for Anna.", "It's a double room for Anna."),
    ("She's on plan B for now.", "She's on plan B for now."),
    ("I'd say it's O'Brien-Smith.", "I'd say it's O'Brien-Smith."),
]


@pytest.mark.parametrize(("heard", "given"), CASES)
def test_spelled_letters_become_one_word(heard: str, given: str):
    assert with_spelled_words(heard) == given


def test_a_name_spelled_with_a_pause_is_one_word():
    words = continued("It's spelled w o l.", "k o w.")
    assert with_spelled_words(words) == "It's spelled Wolkow."


def test_two_sentences_stay_apart():
    assert continued("Add a contact.", "Her name is Mia.") == "Add a contact. Her name is Mia."
