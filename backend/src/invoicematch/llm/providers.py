import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx2

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OLLAMA_URL = "http://localhost:11434"
GROQ_MODEL = "openai/gpt-oss-20b"


class LlmFailed(Exception):
    pass


@dataclass(frozen=True)
class LlmLimits:
    timeout_seconds: int
    max_output_tokens: int
    per_workspace_per_day: int
    per_day: int


class Provider(Protocol):
    model: str

    def ask(self, instructions: str, data: str, schema: dict) -> object: ...


@dataclass(frozen=True)
class Ollama:
    model: str
    limits: LlmLimits
    url: str = OLLAMA_URL
    transport: httpx2.BaseTransport | None = None

    def ask(self, instructions: str, data: str, schema: dict) -> object:
        body = {
            "model": self.model,
            "messages": messages(instructions, data),
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "seed": 1, "num_predict": self.limits.max_output_tokens},
        }
        answer = post(f"{self.url}/api/chat", body, {}, self.limits, self.transport)
        return parse(answer, lambda found: (found["done_reason"], found["message"]["content"]))


@dataclass(frozen=True)
class Groq:
    model: str
    limits: LlmLimits
    api_key: str = field(repr=False)
    transport: httpx2.BaseTransport | None = None

    def ask(self, instructions: str, data: str, schema: dict) -> object:
        body = {
            "model": self.model,
            "messages": messages(instructions, data),
            "temperature": 0,
            "seed": 1,
            "reasoning_effort": "low",
            "max_completion_tokens": self.limits.max_output_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        answer = post(GROQ_URL, body, headers, self.limits, self.transport)
        return parse(answer, first_choice)


def first_choice(answer: dict) -> tuple[str, str]:
    choice = answer["choices"][0]
    return choice["finish_reason"], choice["message"]["content"]


def messages(instructions: str, data: str) -> list[dict[str, str]]:
    return [{"role": "system", "content": instructions}, {"role": "user", "content": data}]


def post(
    url: str, body: dict, headers: dict, limits: LlmLimits, transport: httpx2.BaseTransport | None
) -> object:
    try:
        with httpx2.Client(timeout=limits.timeout_seconds, transport=transport) as client:
            response = client.post(url, json=body, headers=headers)
    except httpx2.HTTPError as error:
        raise LlmFailed(type(error).__name__) from None
    if response.status_code != 200:
        raise LlmFailed(f"HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError:
        raise LlmFailed("The answer was not JSON") from None


def parse(answer: object, read) -> object:
    try:
        reason, content = read(answer)
        if reason != "stop":
            raise LlmFailed("The answer was cut off")
        return json.loads(content)
    except (KeyError, IndexError, TypeError, ValueError):
        raise LlmFailed("The answer had an unexpected shape") from None


def load_llm_limits(path: Path) -> LlmLimits:
    return LlmLimits(**tomllib.loads(path.read_text(encoding="utf-8"))["llm"])


def provider_from(environment: Mapping[str, str], limits: LlmLimits) -> Provider | None:
    name = environment.get("LLM_PROVIDER", "").lower()
    model = environment.get("LLM_MODEL", "")
    if name in ("", "off"):
        return None
    if name == "ollama" and model:
        return Ollama(model, limits, (environment.get("OLLAMA_URL") or OLLAMA_URL).rstrip("/"))
    if name == "groq" and environment.get("GROQ_API_KEY"):
        return Groq(model or GROQ_MODEL, limits, environment["GROQ_API_KEY"])
    raise ValueError("LLM_PROVIDER must be off, ollama with LLM_MODEL, or groq with GROQ_API_KEY")
