"""Messages API: Claude, and services that speak the same format."""

import json

import anthropic

from ...application.llm import (
    LLMInvalidResponse,
    LLMRateLimited,
    LLMResponse,
    LLMUnavailable,
    Message,
    ToolCall,
    ToolSpec,
    Usage,
)


def _wire(messages: list[Message]) -> tuple[str, list[dict]]:
    """Split off the system text, and group consecutive tool results into one user message."""
    system = "\n\n".join(m.content for m in messages if m.role == "system")
    wire: list[dict] = []
    for message in messages:
        if message.role == "system":
            continue
        if message.role == "tool":
            block = {"type": "tool_result", "tool_use_id": message.tool_call_id,
                     "content": message.content}
            if wire and wire[-1]["role"] == "user" and isinstance(wire[-1]["content"], list):
                wire[-1]["content"].append(block)
            else:
                wire.append({"role": "user", "content": [block]})
        elif message.role == "assistant" and message.provider_data is not None:
            wire.append({"role": "assistant", "content": message.provider_data})
        elif message.role == "assistant" and message.tool_calls:
            blocks = [{"type": "text", "text": message.content}] if message.content else []
            blocks += [{"type": "tool_use", "id": c.id, "name": c.name,
                        "input": json.loads(c.arguments)} for c in message.tool_calls]
            wire.append({"role": "assistant", "content": blocks})
        else:
            wire.append({"role": message.role, "content": message.content})
    return system, wire


class AnthropicLLM:
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str | None = None,
        thinking: dict | None = None,
        http_client=None,
        max_retries: int = 2,
    ) -> None:
        self.model = model
        self.name = f"anthropic/{model}"
        self.thinking = thinking
        self.client = anthropic.Anthropic(
            api_key=api_key, base_url=base_url, http_client=http_client,
            max_retries=max_retries, timeout=60,
        )

    def complete(
        self, messages: list[Message], tools: list[ToolSpec], max_tokens: int = 1500
    ) -> LLMResponse:
        system, wire = _wire(messages)
        options = {"thinking": self.thinking} if self.thinking else {}
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=wire,
                tools=[{"name": t.name, "description": t.description,
                        "input_schema": t.parameters} for t in tools],
                **options,
            )
        except anthropic.RateLimitError as error:
            raise LLMRateLimited(str(error)) from error
        except anthropic.AnthropicError as error:
            raise LLMUnavailable(str(error)) from error
        if response.stop_reason == "refusal":
            raise LLMInvalidResponse("the model refused")
        usage = response.usage
        cached = usage.cache_read_input_tokens or 0
        return LLMResponse(
            message=Message(
                role="assistant",
                content="".join(b.text for b in response.content if b.type == "text"),
                tool_calls=[ToolCall(id=b.id, name=b.name, arguments=json.dumps(b.input))
                            for b in response.content if b.type == "tool_use"],
                # Sent back unchanged, which keeps any thinking blocks intact.
                provider_data=[b.model_dump(exclude_none=True) for b in response.content],
            ),
            usage=Usage(
                input_tokens=usage.input_tokens + cached + (usage.cache_creation_input_tokens or 0),
                cached_tokens=cached,
                output_tokens=usage.output_tokens,
            ),
        )
