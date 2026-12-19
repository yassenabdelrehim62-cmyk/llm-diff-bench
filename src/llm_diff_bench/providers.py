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

# "Thinking" models (Gemini 3.x, OpenAI reasoning models) spend part of the output budget on
# hidden reasoning, so the limit has to be generous or the answer gets cut off mid-code.
# Override with LDB_MAX_OUTPUT_TOKENS.
DEFAULT_MAX_OUTPUT_TOKENS = {"anthropic": 16000, "gemini": 32768}


def max_output_tokens(provider: str) -> int:
    env = os.environ.get("LDB_MAX_OUTPUT_TOKENS")
    return int(env) if env else DEFAULT_MAX_OUTPUT_TOKENS[provider]


class ProviderError(Exception):
    """The provider could not produce an answer (bad key, HTTP error, ...)."""

    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


# Server overload and rate limits are temporary; an empty account is not.
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504, 529}
PERMANENT_MARKERS = ("insufficient_quota", "credit_balance", "billing", "exceeded your current quota")
RETRY_DELAYS = (10, 30, 60)   # seconds; override with LDB_RETRY_DELAYS="1,2"


def _is_retryable(status: int, body: str) -> bool:
    if status not in RETRYABLE_STATUS:
        return False
    lowered = body.lower()
    return not any(marker in lowered for marker in PERMANENT_MARKERS)


def retry_delays() -> tuple[float, ...]:
    env = os.environ.get("LDB_RETRY_DELAYS")
    if env is not None:
        return tuple(float(x) for x in env.split(",") if x.strip())
    return RETRY_DELAYS


@dataclass
class Completion:
    text: str
    latency_s: float
    input_tokens: int | None = None
    output_tokens: int | None = None      # everything billed as output, hidden reasoning included
    reasoning_tokens: int | None = None   # the hidden-reasoning part, when the API reports it
    finish_reason: str | None = None
    truncated: bool = False               # stopped because it hit the output-token limit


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
        raise ProviderError(f"HTTP {exc.code}: {detail}", status=exc.code,
                            retryable=_is_retryable(exc.code, detail)) from None
    except urllib.error.URLError as exc:
        raise ProviderError(f"network error: {exc.reason}", retryable=True) from None
    except TimeoutError:
        raise ProviderError(f"request timed out after {timeout}s", retryable=True) from None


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
                 transport: Transport | None = None, sleep: Callable[[float], None] = time.sleep):
        env_model = os.environ.get(f"LDB_{self.name.upper()}_MODEL")
        super().__init__(model or env_model or DEFAULT_MODELS[self.name])
        self.api_key = api_key if api_key is not None else os.environ.get(API_KEY_ENV[self.name], "")
        self.transport = transport or http_post_json
        self.sleep = sleep
        self.retries_used = 0

    def _send(self, url: str, headers: dict, body: dict) -> dict:
        """Call the API, retrying temporary failures (overload, rate limits, timeouts)."""
        delays = retry_delays()
        for attempt in range(len(delays) + 1):
            try:
                return self.transport(url, headers, body)
            except ProviderError as exc:
                if not exc.retryable or attempt == len(delays):
                    if attempt:
                        raise ProviderError(f"{exc} (after {attempt} retries)", exc.status) from None
                    raise
                self.retries_used += 1
                self.sleep(delays[attempt])
        raise AssertionError("unreachable")  # pragma: no cover

    def complete(self, prompt: str, task: Task) -> Completion:
        if not self.api_key:
            raise ProviderError(f"{API_KEY_ENV[self.name]} is not set")
        url, headers, body = self.build_request(prompt)
        start = time.perf_counter()
        reply = self._send(url, headers, body)
        latency = time.perf_counter() - start
        completion = self.parse_reply(reply)
        completion.latency_s = latency
        return completion

    def build_request(self, prompt: str) -> tuple[str, dict, dict]:  # pragma: no cover
        raise NotImplementedError

    def parse_reply(self, reply: dict) -> Completion:  # pragma: no cover
        raise NotImplementedError


class AnthropicProvider(_HTTPProvider):
    name = "anthropic"

    def build_request(self, prompt):
        return (
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": max_output_tokens("anthropic"),
                "messages": [{"role": "user", "content": prompt}],
            },
        )

    def parse_reply(self, reply):
        try:
            text = "".join(b.get("text", "") for b in reply["content"] if b.get("type") == "text")
        except (KeyError, TypeError):
            raise ProviderError(f"unexpected Anthropic reply: {str(reply)[:300]}") from None
        usage = reply.get("usage", {})
        stop = reply.get("stop_reason")
        return Completion(text, 0.0, usage.get("input_tokens"), usage.get("output_tokens"),
                          finish_reason=stop, truncated=stop == "max_tokens")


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
            choice = reply["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"unexpected OpenAI reply: {str(reply)[:300]}") from None
        usage = reply.get("usage", {})
        details = usage.get("completion_tokens_details") or {}
        finish = choice.get("finish_reason")
        return Completion(text, 0.0, usage.get("prompt_tokens"), usage.get("completion_tokens"),
                          reasoning_tokens=details.get("reasoning_tokens"),
                          finish_reason=finish, truncated=finish == "length")


class GeminiProvider(_HTTPProvider):
    name = "gemini"

    def build_request(self, prompt):
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.api_key},
            {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": max_output_tokens("gemini")},
            },
        )

    def parse_reply(self, reply):
        try:
            candidate = reply["candidates"][0]
            parts = candidate.get("content", {}).get("parts", [])
            # thought summaries (if any) are flagged with "thought": true and are not the answer
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError(f"unexpected Gemini reply: {str(reply)[:300]}") from None
        usage = reply.get("usageMetadata", {})
        visible = usage.get("candidatesTokenCount")
        thoughts = usage.get("thoughtsTokenCount")
        output = None if visible is None and thoughts is None else (visible or 0) + (thoughts or 0)
        finish = candidate.get("finishReason")
        return Completion(text, 0.0, usage.get("promptTokenCount"), output,
                          reasoning_tokens=thoughts, finish_reason=finish,
                          truncated=finish == "MAX_TOKENS")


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
