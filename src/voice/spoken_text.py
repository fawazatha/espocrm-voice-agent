import logging
import re

LOGGER = logging.getLogger(__name__)

SYMBOL_WORDS = {
    "@": "at",
    ".": "dot",
    "_": "underscore",
    "-": "dash",
    "+": "plus",
}
SYMBOL = re.compile(r"[@._+-]")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# The models often say the domain aloud but leave symbols in the name part,
# as in "jose_obrien-smith at example dot com"
HALF_SPOKEN_NAME_PART = re.compile(r"(?<!\S)[\w.+-]*\w[._+-][\w.+-]*(?= at [\w-]+ dot )")
SPACES = re.compile(r"\s{2,}")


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


def symbol_word(match: re.Match) -> str:
    return f" {SYMBOL_WORDS[match.group()]} "


def say_symbols(match: re.Match) -> str:
    return SYMBOL.sub(symbol_word, match.group()).strip()


def spoken_form(text: str) -> str:
    """
    The voice reads "jose_obrien" as "jose obrien" and may skip a dash,
    so a caller hearing an address back could not tell it was right. Every
    symbol in an address is turned into its word before the text is spoken.
    Other words, such as hyphenated names, are left alone.
    """
    spoken = EMAIL.sub(say_symbols, text)
    spoken = HALF_SPOKEN_NAME_PART.sub(say_symbols, spoken)
    return SPACES.sub(" ", spoken)
