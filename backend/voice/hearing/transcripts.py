import re

# One letter being spelled, with the ways people say it: "double n", and
# "v as in Victor" or "v for Victor"
SPELLED_LETTER = r"(?:double[ -])?[^\W\d_](?:,? (?:as in|for) [^\W\d_]{2,})?"
# Three letters or more, so "T J Smith" and "a I" stay as they are. A full
# stop followed by a space ends the run, because what comes after it is a
# new sentence: "c h a n. I want".
SPELLED_WORD = re.compile(
    rf"(?<![\w'])(?:{SPELLED_LETTER}(?:, ?|[ .-])){{2,}}{SPELLED_LETTER}(?![\w'])",
    re.IGNORECASE,
)
LETTER_IN_RUN = re.compile(
    r"(?P<double>double[ -])?(?P<letter>[^\W\d_])(?![^\W\d_])(?:,? (?:as in|for) [^\W\d_]{2,})?",
    re.IGNORECASE,
)
# Flux writes spelled letters in lower case, so a capital I after them is
# the caller going on: "c h a n I think"
PRONOUN_AT_END = re.compile(r"(?P<letters>.*[a-z])(?P<rest>,? I)$")


def normalized(transcript: str) -> str:
    """
    The punctuation of a sentence can change while it is still being said,
    so transcripts are compared on their words only
    """
    words = "".join(
        character.lower()
        for character in transcript
        if character.isalnum() or character.isspace()
    )
    return " ".join(words.split())


def join_letters(match: re.Match) -> str:
    run = match.group()
    rest = ""
    pronoun = PRONOUN_AT_END.match(run)
    if pronoun is not None:
        run = pronoun["letters"]
        rest = pronoun["rest"]

    letters = [
        letter["letter"] * (2 if letter["double"] else 1)
        for letter in LETTER_IN_RUN.finditer(run)
    ]
    if len(letters) < 3:
        return match.group()

    return "".join(letters).capitalize() + rest


def with_spelled_words(transcript: str) -> str:
    """
    Given "w o l k o w", the models typed "Volkow", the spelling they know
    better. Joined here, the letters reach them as one word to copy.
    """
    return SPELLED_WORD.sub(join_letters, transcript)


def continued(earlier: str, later: str) -> str:
    """
    The words of one sentence that Flux heard as two turns. It ends each
    turn with a full stop, which would cut a name being spelled in two.
    """
    if re.search(r"(?<![\w'])[^\W\d_]\.$", earlier):
        earlier = earlier.removesuffix(".")

    return f"{earlier} {later}"
