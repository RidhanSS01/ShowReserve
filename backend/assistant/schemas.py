from ninja import Field, Schema

from bookings.schemas import HoldOut
from showreserve.schemas import Text


class MessageIn(Schema):
    text: Text = Field(min_length=1, max_length=500)


class ChatMessage(Schema):
    role: str = Field(description="user | assistant")
    text: str


class ChatOut(Schema):
    enabled: bool
    messages: list[ChatMessage]
    hold: HoldOut | None = Field(description="The user's real hold. Show this, whatever the assistant says.")
