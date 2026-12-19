from uuid import uuid4


def unique_last_name() -> str:
    """
    The demo is shared and keeps every record, so each run needs a name no
    earlier run or other visitor has used, or the duplicate check fires
    """
    letters = "".join(
        character
        for character in uuid4().hex
        if character.isalpha()
    )
    return "Cedrictest" + letters[:6].capitalize()
