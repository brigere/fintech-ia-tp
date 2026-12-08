"""Replays a script. For tests."""

from ...application.llm import LLMResponse, LLMUnavailable, Message, ToolSpec


class FakeLLM:
    name = "fake/script"

    def __init__(self, replies: list[Message]) -> None:
        self.replies = list(replies)
        self.seen: list[list[Message]] = []

    def complete(
        self, messages: list[Message], tools: list[ToolSpec], max_tokens: int = 1500
    ) -> LLMResponse:
        self.seen.append(list(messages))
        if not self.replies:
            raise LLMUnavailable("the script is over")
        return LLMResponse(message=self.replies.pop(0))
