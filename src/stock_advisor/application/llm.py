"""The model provider port, in the application's own terms. No vendor types cross it."""

from typing import Any, Literal, Protocol

from pydantic import BaseModel


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: str  # raw JSON; the application validates it


class Message(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[ToolCall] = []
    tool_call_id: str | None = None
    # Whatever an adapter needs to get back on the next turn, such as reasoning blocks.
    provider_data: Any = None


class ToolSpec(BaseModel):
    name: str
    description: str
    parameters: dict  # JSON Schema of an object


class Usage(BaseModel):
    input_tokens: int = 0  # all input, including cached
    cached_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            cached_tokens=self.cached_tokens + other.cached_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


class LLMResponse(BaseModel):
    message: Message
    usage: Usage = Usage()


class LLMError(Exception):
    pass


class LLMUnavailable(LLMError):
    """Cannot reach the provider, or it refuses the request."""


class LLMRateLimited(LLMError):
    pass


class LLMInvalidResponse(LLMError):
    pass


class LLMProvider(Protocol):
    name: str  # "provider/model", recorded with results

    def complete(
        self, messages: list[Message], tools: list[ToolSpec], max_tokens: int = 1500
    ) -> LLMResponse:
        """Raises LLMError."""
