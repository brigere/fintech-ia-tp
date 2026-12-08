"""Every LLM adapter must satisfy this. The real SDKs run against a fake HTTP server."""

import json

import httpx2 as httpx
import pytest

from stock_advisor.adapters.llm.anthropic import AnthropicLLM
from stock_advisor.adapters.llm.fake import FakeLLM
from stock_advisor.adapters.llm.openai_compatible import OpenAICompatibleLLM
from stock_advisor.application.llm import (
    LLMRateLimited,
    LLMUnavailable,
    Message,
    ToolCall,
    ToolSpec,
)

TOOL = ToolSpec(name="lookup", description="Look up a ticker.", parameters={
    "type": "object", "properties": {"ticker": {"type": "string"}}, "required": ["ticker"]})
QUESTION = [Message(role="system", content="Be brief."), Message(role="user", content="KO?")]


def openai_reply(content=None, tool_calls=None):
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 7, "total_tokens": 107,
                      "prompt_cache_hit_tokens": 60}}


class OpenAIServer:
    """Replies in order, and records each request body."""

    def __init__(self):
        self.requests = []
        self.replies = []

    def handle(self, request):
        self.requests.append(json.loads(request.content))
        status, body = self.replies.pop(0)
        return httpx.Response(status, json=body)

    def adapter(self):
        client = httpx.Client(transport=httpx.MockTransport(self.handle))
        return OpenAICompatibleLLM(
            model="m", api_key="k", base_url="http://test", http_client=client,
            extra_body={"thinking": {"type": "disabled"}}, max_retries=0,
        )

    def will_call_tool(self):
        call = {"id": "call_1", "type": "function",
                "function": {"name": "lookup", "arguments": '{"ticker": "KO"}'}}
        self.replies.append((200, openai_reply(tool_calls=[call])))

    def will_say(self, text):
        self.replies.append((200, openai_reply(content=text)))

    def will_fail(self, status):
        self.replies.append((status, {"error": {"message": "nope"}}))

    def tool_result_was_sent(self):
        return any(m.get("role") == "tool" and m.get("tool_call_id") == "call_1"
                   for m in self.requests[-1]["messages"])


def anthropic_reply(blocks, stop_reason):
    return {"id": "m", "type": "message", "role": "assistant", "model": "m", "content": blocks,
            "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 40, "output_tokens": 7, "cache_read_input_tokens": 60}}


class AnthropicServer(OpenAIServer):
    def adapter(self):
        client = httpx.Client(transport=httpx.MockTransport(self.handle))
        return AnthropicLLM(model="m", api_key="k", base_url="http://test", http_client=client,
                            thinking={"type": "disabled"}, max_retries=0)

    def will_call_tool(self):
        block = {"type": "tool_use", "id": "call_1", "name": "lookup", "input": {"ticker": "KO"}}
        self.replies.append((200, anthropic_reply([block], "tool_use")))

    def will_say(self, text):
        self.replies.append((200, anthropic_reply([{"type": "text", "text": text}], "end_turn")))

    def will_fail(self, status):
        self.replies.append((status, {"type": "error", "error": {"type": "x", "message": "no"}}))

    def tool_result_was_sent(self):
        return any(
            block.get("type") == "tool_result" and block.get("tool_use_id") == "call_1"
            for message in self.requests[-1]["messages"] if message["role"] == "user"
            and isinstance(message["content"], list) for block in message["content"])


SERVERS = {"openai_compatible": OpenAIServer, "anthropic": AnthropicServer}


@pytest.fixture(params=SERVERS)
def server(request):
    return SERVERS[request.param]()


def round_trip(llm):
    first = llm.complete(QUESTION, [TOOL])
    [call] = first.message.tool_calls
    result = Message(role="tool", tool_call_id=call.id, content="flat")
    second = llm.complete([*QUESTION, first.message, result], [TOOL])
    return first, call, second


def test_tool_call_round_trip(server):
    server.will_call_tool()
    server.will_say("Hold.")
    first, call, second = round_trip(server.adapter())
    assert (call.name, json.loads(call.arguments)) == ("lookup", {"ticker": "KO"})
    assert second.message.content == "Hold." and second.message.tool_calls == []
    assert server.tool_result_was_sent()
    assert (first.usage.input_tokens, first.usage.cached_tokens, first.usage.output_tokens) == (
        100, 60, 7)


@pytest.mark.parametrize("status,error", [
    (429, LLMRateLimited), (500, LLMUnavailable), (401, LLMUnavailable)])
def test_sdk_errors_become_application_errors(server, status, error):
    server.will_fail(status)
    with pytest.raises(error):
        server.adapter().complete(QUESTION, [TOOL])


def test_openai_adapter_sends_extra_options_and_a_token_cap():
    server = OpenAIServer()
    server.will_say("ok")
    server.adapter().complete(QUESTION, [TOOL], max_tokens=123)
    sent = server.requests[0]
    assert sent["thinking"] == {"type": "disabled"} and sent["max_tokens"] == 123


def test_fake_adapter_replays_a_script_and_records_messages():
    call = ToolCall(id="call_1", name="lookup", arguments='{"ticker": "KO"}')
    llm = FakeLLM([Message(role="assistant", tool_calls=[call]),
                   Message(role="assistant", content="Hold.")])
    _, _, second = round_trip(llm)
    assert second.message.content == "Hold."
    assert llm.seen[-1][-1].content == "flat"
    with pytest.raises(LLMUnavailable):
        llm.complete(QUESTION, [TOOL])


def test_anthropic_adapter_shapes_the_request():
    server = AnthropicServer()
    server.will_say("ok")
    calls = [ToolCall(id=f"call_{i}", name="lookup", arguments='{"ticker": "KO"}') for i in (1, 2)]
    server.adapter().complete([
        *QUESTION,
        Message(role="assistant", tool_calls=calls),
        Message(role="tool", tool_call_id="call_1", content="a"),
        Message(role="tool", tool_call_id="call_2", content="b"),
    ], [TOOL])
    sent = server.requests[0]
    assert sent["system"] == "Be brief." and sent["thinking"] == {"type": "disabled"}
    assert [m["role"] for m in sent["messages"]] == ["user", "assistant", "user"]
    assert len(sent["messages"][-1]["content"]) == 2  # both results in one message
    assert sent["tools"][0]["input_schema"]["required"] == ["ticker"]
