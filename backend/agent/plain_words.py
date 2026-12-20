import re

RANGE_DASH = re.compile(r"(?<=\d)\s*[–—]\s*(?=\d)")
LONG_DASH = re.compile(r"\s*[–—]\s*|\s+-{1,2}\s+")
SEMICOLON = re.compile(r"\s*;\s*(\w?)")
LOOSE_COMMA = re.compile(r",\s*(?=[.,!?]|$)")


def new_sentence(match: re.Match) -> str:
    return f". {match.group(1).upper()}"


def plain_words(reply: str) -> str:
    """
    Replies are shown as they are spoken, and nobody talks in semicolons
    or dashes. The prompts ask for plain punctuation, and this makes sure.
    """
    plain = RANGE_DASH.sub(" to ", reply)
    plain = LONG_DASH.sub(", ", plain)
    plain = SEMICOLON.sub(new_sentence, plain)
    return LOOSE_COMMA.sub("", plain).strip()
