"""Model providers.

Each provider turns a prompt into a :class:`Completion`. The three real
providers call the vendors' HTTP APIs directly with the standard library,
so the tool has no runtime dependencies. Two offline providers exist for
checking tasks without spending tokens:

* ``oracle``   – answers with the task's reference solution (should pass)
* ``baseline`` – answers with the untouched starter code (should fail)
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from .tasks import Task

# Defaults can be overridden with --model provider=name or the
# LDB_<PROVIDER>_MODEL environment variable. Model names change often,
# so check each vendor's model list if a call fails with "model not found".
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-6.3-astra",
    "gemini": "gemini-3.6-flash",
}

API_KEY_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
}

MAX_OUTPUT_TOKENS = 4096


class ProviderError(Exception):
    """The provider could not produce an answer (bad key, HTTP error, ...)."""


@dataclass
class Completion:
    text: str
    latency_s: float
    input_tokens: int | None = None
    output_tokens: int | None = None


# A transport takes (url, headers, body) and returns the decoded JSON reply.
Transport = Callable[[str, dict, dict], dict]


def http_post_json(url: str, headers: dict, body: dict, timeout: int = 180) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for key, value in headers.items():
        req.add_header(key, value)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise ProviderError(f"HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise ProviderError(f"network error: {exc.reason}") from None


class Provider:
    name: str = "provider"

    def __init__(self, model: str | None = None):
        self.model = model or ""

    @property
    def label(self) -> str:
        return f"{self.name}:{self.model}" if self.model else self.name

    def complete(self, prompt: str, task: Task) -> Completion:  # pragma: no cover - interface
        raise NotImplementedError


class _HTTPProvider(Provider):
    def __init__(self, model: str | None = None, api_key: str | None = None,
                 transport: Transport | None = None):
        env_model = os.environ.get(f"LDB_{self.name.upper()}_MODEL")
        super().__init__(model or env_model or DEFAULT_MODELS[self.name])
        self.api_key = api_key if api_key is not None else os.environ.get(API_KEY_ENV[self.name], "")
        self.transport = transport or http_post_json

    def complete(self, prompt: str, task: Task) -> Completion:
        if not self.api_key:
            raise ProviderError(f"{API_KEY_ENV[self.name]} is not set")
        url, headers, body = self.build_request(prompt)
        start = time.perf_counter()
        reply = self.transport(url, headers, body)
        latency = time.perf_counter() - start
        text, tin, tout = self.parse_reply(reply)
        return Completion(text=text, latency_s=latency, input_tokens=tin, output_tokens=tout)

    def build_request(self, prompt: str) -> tuple[str, dict, dict]:  # pragma: no cover
        raise NotImplementedError

    def parse_reply(self, reply: dict) -> tuple[str, int | None, int | None]:  # pragma: no cover
        raise NotImplementedError


class AnthropicProvider(_HTTPProvider):
    name = "anthropic"

    def build_request(self, prompt):
        return (
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": MAX_OUTPUT_TOKENS,
                "messages": [{"role": "user", "content": prompt}],
            },
        )

    def parse_reply(self, reply):
        try:
            text = "".join(b.get("text", "") for b in reply["content"] if b.get("type") == "text")
        except (KeyError, TypeError):
            raise ProviderError(f"unexpected Anthropic reply: {str(reply)[:300]}") from None
        usage = reply.get("usage", {})
        return text, usage.get("input_tokens"), usage.get("output_tokens")


class OpenAIProvider(_HTTPProvider):
    name = "openai"

    def build_request(self, prompt):
        return (
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {self.api_key}"},
            {"model": self.model, "messages": [{"role": "user", "content": prompt}]},
        )

    def parse_reply(self, reply):
        try:
            text = reply["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"unexpected OpenAI reply: {str(reply)[:300]}") from None
        usage = reply.get("usage", {})
        return text, usage.get("prompt_tokens"), usage.get("completion_tokens")


class GeminiProvider(_HTTPProvider):
    name = "gemini"

    def build_request(self, prompt):
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.api_key},
            {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS},
            },
        )

    def parse_reply(self, reply):
        try:
            parts = reply["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"unexpected Gemini reply: {str(reply)[:300]}") from None
        usage = reply.get("usageMetadata", {})
        return text, usage.get("promptTokenCount"), usage.get("candidatesTokenCount")


class OracleProvider(Provider):
    """Returns the reference solution. Every test should pass."""

    name = "oracle"

    def complete(self, prompt, task):
        return Completion(text=f"```python\n{task.solution_code}```", latency_s=0.0)


class BaselineProvider(Provider):
    """Returns the starter code unchanged. Tests should fail, or the task is too easy."""

    name = "baseline"

    def complete(self, prompt, task):
        return Completion(text=f"```python\n{task.starter_code}```", latency_s=0.0)


PROVIDERS: dict[str, type[Provider]] = {
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "gemini": GeminiProvider,
    "oracle": OracleProvider,
    "baseline": BaselineProvider,
}

# Friendly names people actually type.
ALIASES = {"claude": "anthropic", "chatgpt": "openai", "gpt": "openai", "google": "gemini"}


def make_provider(name: str, model: str | None = None) -> Provider:
    key = ALIASES.get(name.lower(), name.lower())
    if key not in PROVIDERS:
        raise ValueError(f"unknown provider '{name}' (choose from {', '.join(PROVIDERS)})")
    return PROVIDERS[key](model) if key in DEFAULT_MODELS else PROVIDERS[key]()
