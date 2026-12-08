"""Chat Completions API: DeepSeek, OpenAI and other compatible services."""

import openai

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


def _wire(message: Message) -> dict:
    if message.provider_data is not None:
        return message.provider_data
    if message.role == "tool":
        return {"role": "tool", "tool_call_id": message.tool_call_id, "content": message.content}
    wire = {"role": message.role, "content": message.content}
    if message.tool_calls:
        wire["tool_calls"] = [
            {"id": c.id, "type": "function",
             "function": {"name": c.name, "arguments": c.arguments}}
            for c in message.tool_calls
        ]
    return wire


class OpenAICompatibleLLM:
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str | None = None,
        extra_body: dict | None = None,
        http_client=None,
        max_retries: int = 2,
    ) -> None:
        self.model = model
        self.name = f"openai_compatible/{model}"
        self.extra_body = extra_body
        self.client = openai.OpenAI(
            api_key=api_key, base_url=base_url, http_client=http_client,
            max_retries=max_retries, timeout=60,
        )

    def complete(
        self, messages: list[Message], tools: list[ToolSpec], max_tokens: int = 1500
    ) -> LLMResponse:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[_wire(m) for m in messages],
                tools=[{"type": "function", "function": t.model_dump()} for t in tools],
                max_tokens=max_tokens,
                extra_body=self.extra_body,
            )
        except openai.RateLimitError as error:
            raise LLMRateLimited(str(error)) from error
        except openai.OpenAIError as error:
            raise LLMUnavailable(str(error)) from error
        if not response.choices:
            raise LLMInvalidResponse("no choices")
        reply = response.choices[0].message
        usage = response.usage
        cached = 0
        if usage:
            details = usage.prompt_tokens_details
            # DeepSeek reports its own field; OpenAI nests it in the details.
            cached = getattr(usage, "prompt_cache_hit_tokens", None) or (
                details.cached_tokens if details else 0) or 0
        return LLMResponse(
            message=Message(
                role="assistant",
                content=reply.content or "",
                tool_calls=[
                    ToolCall(id=c.id, name=c.function.name, arguments=c.function.arguments)
                    for c in reply.tool_calls or []
                ],
                provider_data=reply.model_dump(exclude_none=True),
            ),
            usage=Usage(
                input_tokens=usage.prompt_tokens, cached_tokens=cached,
                output_tokens=usage.completion_tokens,
            ) if usage else Usage(),
        )
