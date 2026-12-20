from typing import Literal

from pydantic import BaseModel
from pydantic import Field

# The contact fields the agent works with, mapped to the selector of the
# input that holds each one on the create form (see docs/ESPOCRM_MAP.md)
FIELD_SELECTORS = {
    "first_name": 'input[data-name="firstName"]',
    "last_name": 'input[data-name="lastName"]',
    "email": '.cell[data-name="emailAddress"] input.email-address',
    "phone": '.cell[data-name="phoneNumber"] input.phone-number',
    "street": 'textarea[data-name="addressStreet"]',
    "city": 'input[data-name="addressCity"]',
    "state": 'input[data-name="addressState"]',
    "postal_code": 'input[data-name="addressPostalCode"]',
    "country": 'input[data-name="addressCountry"]',
    "description": 'textarea[data-name="description"]',
    "birthday": 'input[data-name="birthday"]',
}

CONTACT_FIELDS = list(FIELD_SELECTORS)

# Date fields open a picker on focus, which is closed after typing so it does
# not cover the fields below. The demo shows dates as MM/DD/YYYY.
DATE_FIELDS = {"birthday"}
DATE_FORMAT = "%m/%d/%Y"


class FormState(BaseModel):
    """
    What the create form shows right now, read from the page, so the agent
    compares against the screen and never against what it meant to type
    """
    values: dict[str, str]
    accounts: list[str]
    errors: list[str]


class DuplicateMatch(BaseModel):
    name: str
    account: str
    email: str


class SavedRecord(BaseModel):
    url: str
    record_id: str
    values: dict[str, str]


class SaveOutcome(BaseModel):
    """
    Save ends one of three ways on EspoCRM, and each needs a different next
    step from the agent, so the outcome says which one happened
    """
    status: Literal["saved", "invalid", "duplicate", "cancelled"]
    record: SavedRecord | None = None
    errors: list[str] = Field(default_factory=list)
    duplicates: list[DuplicateMatch] = Field(default_factory=list)
