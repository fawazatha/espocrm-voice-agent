# What Deepgram Flux reports about a turn, in the order it happens
TURN_EVENTS = [
    "on_start_of_turn",
    "on_update",
    "on_turn_resumed",
    "on_eager_end_of_turn",
    "on_end_of_turn",
]

# Words the caller is likely to say that speech recognition could mishear
KEYTERMS = [
    "EspoCRM",
    "contact",
    "account",
    "Acme",
]

# While the CRM worker works, a progress line plays once the caller has heard
# nothing for this long. The talker's reply has already acknowledged the turn,
# so this only covers the gap until the CRM worker reports back.
SILENCE_LIMIT_SECONDS = 2.0
MAX_FILLERS_PER_JOB = 2
WATCH_INTERVAL_SECONDS = 0.1

# A reply's audio has to arrive within this, and its player has to exit
# within the audio's own length plus the grace, or it is stopped. A stuck
# player must never hold up what comes after it.
REPLY_STREAM_TIMEOUT_SECONDS = 20.0
PLAYER_GRACE_SECONDS = 2.0

# A reply cut off this soon after it started, by the caller going on, was
# an answer to half a sentence. It is dropped and the whole sentence answered.
REJOIN_SECONDS = 2.0

# A quick reply never starts while the caller is talking. This caps the
# wait, in case a noise opened a turn that never formally ends.
MAX_WAIT_FOR_CALLER_SECONDS = 8.0

# Played from disk when the voice service fails, so it cannot fail the same way
SPEECH_FAILED_LINE = "Sorry, my audio dropped for a second. It's written on your screen."

STUCK_WARNING_SECONDS = 30.0
STUCK_CHECK_SECONDS = 1.0

# A step line is skipped once the caller has talked this long while it waits
NARRATION_WAIT_SECONDS = 3.0

# A click or a save holds this long at most for words that are not
# understood yet. Long enough to finish a sentence, for Flux to end the
# turn and for the talker to say what it asks for.
STEP_HOLD_SECONDS = 8.0

# The mic hears a voice up to this long before its first word is recognized
# (0.8 to 1.3 s on recorded calls). A click waits that long after any sound
# to see whether it was speech. Noise that never stops holds it only so long.
SOUND_SETTLE_SECONDS = 1.3
MAX_SOUND_HOLD_SECONDS = 2.5

# What the talker is told the CRM worker is doing, per tool
STEP_NAMES = {
    "update_contact": "typing details into the form",
    "link_account": "looking up the company",
    "read_contact_form": "checking the form",
    "request_confirmation": "checking the form before saving",
    "save_contact": "saving the contact",
    "decide_duplicate": "answering the duplicate warning",
    "discard_contact": "clearing the form",
    "open_contact_form": "opening the new contact form",
    "reopen_saved_contact": "opening the saved contact to correct it",
    "go_to_page": "going to another page",
}

# What the talker is told when the caller went on right after it started
WHOLE_SENTENCE_NOTE = (
    "(The agent's last reply was cut off at once because the caller was still talking. "
    "Answer the caller's whole sentence below as if that reply had not been started.)"
)

# What the CRM worker is told about the call between its turns
ALREADY_SAID_NOTE = '(Already said to the caller just now: "{said}")'
MEANWHILE_NOTE = "(Since your last reply: {events})"
STOPPED_NOTE = (
    "(The caller said this while you were still working, so the work stopped there. "
    "They have not been told how far it got.)"
)
SAVED_UNHEARD_NOTE = "(The contact was saved just before that, and the caller does not know. Tell them so first.)"
NOT_HEARD_NOTE = "(The caller spoke again before hearing any of your last reply.)"
HEARD_PART_NOTE = '(The caller cut your last reply off and heard only: "{heard}...")'
CUT_OFF_MARK = "... (cut off)"
