# Said while the agent works, once the user has heard nothing for a moment.
# Each one names the step that has already started, so it is never a
# claim about a result.
PROGRESS_LINES = {
    "update_contact": "Typing that in.",
    "link_account": "Looking up the company.",
    "read_contact_form": "Let me check the form.",
    "request_confirmation": "Checking the form.",
    "save_contact": "Saving it now.",
    "decide_duplicate": "Okay.",
    "discard_contact": "Clearing the form.",
}

# Rotated, because the same line on every turn sounds like a stuck machine
FIRST_LINES = [
    "One moment.",
    "Let me see.",
    "Just a sec.",
]
STILL_WORKING = "Still on it."

FILLER_PHRASES = [
    *PROGRESS_LINES.values(),
    *FIRST_LINES,
    STILL_WORKING,
]


def progress_phrase(
    tool: str | None,
    said_for: set[str],
    fillers_said: int,
    turn_number: int,
) -> str:
    """
    Names the running step the first time it is heard about, and only
    falls back to a general line when there is nothing new to say
    """
    if tool in PROGRESS_LINES and tool not in said_for:
        said_for.add(tool)
        return PROGRESS_LINES[tool]

    if fillers_said == 0:
        return FIRST_LINES[turn_number % len(FIRST_LINES)]

    return STILL_WORKING
