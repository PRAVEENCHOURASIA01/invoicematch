import json

import httpx2
import pytest

from invoicematch.llm.providers import Groq, LlmFailed, LlmLimits, Ollama, provider_from

LIMITS = LlmLimits(5, 100, 10, 20)
SCHEMA = {"type": "object"}
KEY = "test-key-for-this-test-only"


def ollama(respond) -> Ollama:
    return Ollama("small", LIMITS, transport=httpx2.MockTransport(respond))


def groq(respond) -> Groq:
    return Groq("hosted", LIMITS, KEY, transport=httpx2.MockTransport(respond))


def ollama_answer(content: str, reason: str = "stop") -> httpx2.Response:
    return httpx2.Response(200, json={"done_reason": reason, "message": {"content": content}})


def groq_answer(content: str | None, reason: str = "stop") -> httpx2.Response:
    return httpx2.Response(
        200, json={"choices": [{"finish_reason": reason, "message": {"content": content}}]}
    )


def test_ollama_request_and_answer():
    seen = []

    def respond(request):
        seen.append((str(request.url), json.loads(request.content)))
        return ollama_answer('{"a": 1}')

    assert ollama(respond).ask("rules", "data", SCHEMA) == {"a": 1}
    url, body = seen[0]
    assert url == "http://localhost:11434/api/chat"
    assert (body["format"], body["stream"], body["options"]["temperature"]) == (SCHEMA, False, 0)
    assert [message["role"] for message in body["messages"]] == ["system", "user"]


def test_groq_request_and_answer():
    seen = []

    def respond(request):
        seen.append((request.headers["authorization"], json.loads(request.content)))
        return groq_answer('{"a": 1}')

    assert groq(respond).ask("rules", "data", SCHEMA) == {"a": 1}
    authorization, body = seen[0]
    assert authorization == f"Bearer {KEY}"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert KEY not in json.dumps(body)


def time_out(request):
    raise httpx2.ReadTimeout("slow", request=request)


def refuse(request):
    raise httpx2.ConnectError(f"no connection with {KEY}", request=request)


@pytest.mark.parametrize(
    "respond",
    [
        time_out,
        refuse,
        lambda _: httpx2.Response(429, text=KEY),
        lambda _: httpx2.Response(401, text=KEY),
        lambda _: httpx2.Response(500),
        lambda _: httpx2.Response(200, text="<html>"),
        lambda _: httpx2.Response(200, json=[]),
        lambda _: httpx2.Response(200, json={"choices": []}),
        lambda _: groq_answer(None),
        lambda _: groq_answer("Sure! Here is the JSON"),
        lambda _: groq_answer('{"a": 1}', "length"),
    ],
)
def test_every_failure_is_the_same_kind_and_never_shows_the_key(respond):
    with pytest.raises(LlmFailed) as failure:
        groq(respond).ask("rules", "data", SCHEMA)
    assert KEY not in str(failure.value)
    assert failure.value.__cause__ is None


def test_cut_off_answer_from_ollama_is_refused():
    with pytest.raises(LlmFailed, match="cut off"):
        ollama(lambda _: ollama_answer('{"a": 1}', "length")).ask("rules", "data", SCHEMA)


def test_settings_choose_the_provider():
    assert provider_from({}, LIMITS) is None
    assert provider_from({"LLM_PROVIDER": "off", "GROQ_API_KEY": KEY}, LIMITS) is None
    local = provider_from({"LLM_PROVIDER": "ollama", "LLM_MODEL": "small"}, LIMITS)
    assert (type(local), local.model) == (Ollama, "small")
    hosted = provider_from({"LLM_PROVIDER": "groq", "GROQ_API_KEY": KEY}, LIMITS)
    assert (type(hosted), hosted.model) == (Groq, "openai/gpt-oss-20b")
    assert KEY not in repr(hosted)


@pytest.mark.parametrize(
    "settings", [{"LLM_PROVIDER": "groq"}, {"LLM_PROVIDER": "ollama"}, {"LLM_PROVIDER": "other"}]
)
def test_incomplete_settings_stop_the_start(settings):
    with pytest.raises(ValueError, match="LLM_PROVIDER must be"):
        provider_from(settings, LIMITS)
