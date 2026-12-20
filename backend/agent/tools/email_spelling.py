from difflib import SequenceMatcher

import re
import unicodedata

NAME_FIELDS = {
    "last_name": "last name",
    "first_name": "first name",
}
SHORTEST_PART = 3
# "folkoff" and "Falkov" score 0.62, "sally" and "Sarah" 0.4
SIMILAR = 0.6


def plain_letters(text: str) -> str:
    """
    "José" is jose in an address, which is not a different spelling
    """
    bare = unicodedata.normalize("NFKD", text.lower())
    return "".join(
        character
        for character in bare
        if character.isascii() and character.isalpha()
    )


def email_spelling_question(values: dict[str, str]) -> str:
    """
    An unusual name is often heard one way on its own and another way in
    the email, and only the caller knows which is right. An address that
    has nothing to do with the name, or shortens it, is not questioned.
    """
    local = values["email"].partition("@")[0]
    address_parts = [
        plain_letters(part)
        for part in re.split(r"[._+\-\d]+", local)
    ]
    names = {
        field: plain_letters(values[field])
        for field in NAME_FIELDS
    }
    for field, name in names.items():
        if len(name) < SHORTEST_PART or name in "".join(address_parts):
            continue

        for part in address_parts:
            if len(part) < SHORTEST_PART or part in "".join(names.values()):
                continue

            if SequenceMatcher(None, name, part).ratio() >= SIMILAR:
                return (
                    f'The email has "{part}" but the {NAME_FIELDS[field]} is "{values[field]}". One of them may have '
                    "been misheard. Ask the caller now which spelling is right, and only this once: if they go on "
                    "without answering, leave both as they are and do not bring it up again."
                )

    return ""
