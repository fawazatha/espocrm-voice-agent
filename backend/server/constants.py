from backend.config.constants import PROJECT_ROOT

WEB_DIST_DIR = PROJECT_ROOT / "web" / "dist"

# Every call runs its own Chrome and paid models, so one visitor talks at a
# time and no call goes on for ever
MAX_CALL_SECONDS = 600
END_TIMEOUT_SECONDS = 10

# Each binary message starts with one byte that says what follows
SPEECH_MARK = b"\x01"
PICTURE_MARK = b"\x02"

# Small pieces, so a picture never waits behind a whole reply
SPEECH_PIECE_BYTES = 9600

# The page reports when a clip has finished playing. If that report never
# comes, the clip counts as finished this long after it should have ended.
PLAYED_GRACE_SECONDS = 1.0

# The shape of the frame on a laptop screen. Any narrower and EspoCRM shrinks
# its menu to icons, and a caller being guided could not find "Contacts".
CRM_WINDOW_WIDTH = 1360
CRM_WINDOW_HEIGHT = 1120
# Drawn at twice that size, so it stays sharp on large and high-resolution
# screens. Each page asks for only as many pixels as it can show.
PICTURE_SCALE = 2
MIN_PICTURE_WIDTH = 400
PICTURE_QUALITY = 80

# Most anyone types in one message
MAX_TYPED_CHARACTERS = 1000
# Chrome sends the next picture only once the last one is acknowledged, so
# waiting this long before that caps it at about 12 a second
PICTURE_GAP_SECONDS = 0.08

STATE_CHECK_SECONDS = 0.1

EAGER_THRESHOLD = 0.3

# One chunk of microphone audio is 640 bytes. Anything far bigger is not ours.
MAX_AUDIO_MESSAGE_BYTES = 16000
