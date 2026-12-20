from typing import Annotated
from typing import Literal

from pydantic import BaseModel
from pydantic import Field
from pydantic import TypeAdapter

from backend.server.constants import MAX_TYPED_CHARACTERS
from backend.server.constants import MIN_PICTURE_WIDTH

# The page's copy of these is web/src/shared/events.ts


class StatusEvent(BaseModel):
    type: Literal["status"] = "status"
    status: Literal["opening", "live"]


class HearingEvent(BaseModel):
    """
    The words so far, while the caller is still talking
    """
    type: Literal["hearing"] = "hearing"
    text: str


class LineEvent(BaseModel):
    """
    One line of the conversation. A line sent again with the same number
    replaces the earlier one. An agent line is sent as its speech starts, so
    the page can write it out in time with the voice.
    """
    type: Literal["line"] = "line"
    number: int
    speaker: Literal["caller", "agent"]
    text: str
    cut_off: bool = False


class StepEvent(BaseModel):
    """
    What the browser is doing right now, or nothing
    """
    type: Literal["step"] = "step"
    text: str | None


class CardLine(BaseModel):
    name: str
    label: str
    value: str
    state: Literal["pencil", "ink"]
    old_value: str | None = None


class SavedContact(BaseModel):
    name: str
    url: str


class CardEvent(BaseModel):
    type: Literal["card"] = "card"
    lines: list[CardLine]
    saved: SavedContact | None = None


class SpeechStartEvent(BaseModel):
    type: Literal["speech_start"] = "speech_start"
    clip: int


class SpeechEndEvent(BaseModel):
    """
    All of a clip's audio has been sent, though it is usually still playing
    """
    type: Literal["speech_end"] = "speech_end"
    clip: int


class SpeechStopEvent(BaseModel):
    type: Literal["speech_stop"] = "speech_stop"


class EndedEvent(BaseModel):
    type: Literal["ended"] = "ended"
    reason: Literal["caller", "time_limit", "busy", "crm_unavailable", "error"]


ServerEvent = (
    StatusEvent
    | HearingEvent
    | LineEvent
    | StepEvent
    | CardEvent
    | SpeechStartEvent
    | SpeechEndEvent
    | SpeechStopEvent
    | EndedEvent
)


class StartMessage(BaseModel):
    type: Literal["start"]
    microphone: bool
    # How wide the CRM is on the visitor's screen, in real pixels
    picture_width: int = Field(ge=MIN_PICTURE_WIDTH)


class TypedMessage(BaseModel):
    type: Literal["typed"]
    text: str = Field(min_length=1, max_length=MAX_TYPED_CHARACTERS)


class PlayedMessage(BaseModel):
    """
    A clip has finished playing on the visitor's speaker
    """
    type: Literal["played"]
    clip: int


class EndMessage(BaseModel):
    type: Literal["end"]


PageMessage = Annotated[
    StartMessage | TypedMessage | PlayedMessage | EndMessage,
    Field(discriminator="type"),
]

PAGE_MESSAGE = TypeAdapter(PageMessage)
