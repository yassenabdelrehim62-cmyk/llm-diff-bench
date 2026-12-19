import pytest

from llm_diff_bench.providers import (
    AnthropicProvider, GeminiProvider, OpenAIProvider, ProviderError, make_provider,
)


class FakeTransport:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def __call__(self, url, headers, body):
        self.calls.append((url, headers, body))
        return self.reply


def test_anthropic_request_and_reply(lru_task):
    t = FakeTransport({
        "content": [{"type": "text", "text": "```python\nx=1\n```"}],
        "usage": {"input_tokens": 11, "output_tokens": 7},
    })
    p = AnthropicProvider(model="claude-test", api_key="k", transport=t)
    c = p.complete("hi", lru_task)
    url, headers, body = t.calls[0]
    assert url.endswith("/v1/messages")
    assert headers["x-api-key"] == "k" and "anthropic-version" in headers
    assert body["model"] == "claude-test" and body["messages"][0]["content"] == "hi"
    assert c.text.startswith("```python") and (c.input_tokens, c.output_tokens) == (11, 7)


def test_openai_request_and_reply(lru_task):
    t = FakeTransport({
        "choices": [{"message": {"content": "hello"}}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3},
    })
    p = OpenAIProvider(model="gpt-test", api_key="k", transport=t)
    c = p.complete("hi", lru_task)
    url, headers, body = t.calls[0]
    assert url.endswith("/chat/completions")
    assert headers["Authorization"] == "Bearer k"
    assert c.text == "hello" and (c.input_tokens, c.output_tokens) == (5, 3)


def test_gemini_request_and_reply(lru_task):
    t = FakeTransport({
        "candidates": [{"content": {"parts": [{"text": "a"}, {"text": "b"}]}}],
        "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2},
    })
    p = GeminiProvider(model="gemini-test", api_key="k", transport=t)
    c = p.complete("hi", lru_task)
    url, headers, _ = t.calls[0]
    assert "models/gemini-test:generateContent" in url
    assert headers["x-goog-api-key"] == "k"
    assert c.text == "ab" and (c.input_tokens, c.output_tokens) == (4, 2)


def test_gemini_thinking_tokens_and_truncation(lru_task):
    t = FakeTransport({
        "candidates": [{
            "content": {"parts": [{"text": "plan...", "thought": True}, {"text": "```python\nx = 1"}]},
            "finishReason": "MAX_TOKENS",
        }],
        "usageMetadata": {"promptTokenCount": 500, "candidatesTokenCount": 160, "thoughtsTokenCount": 3900},
    })
    c = GeminiProvider(api_key="k", transport=t).complete("hi", lru_task)
    assert c.text == "```python\nx = 1"          # thought parts are not part of the answer
    assert c.output_tokens == 4060 and c.reasoning_tokens == 3900
    assert c.truncated and c.finish_reason == "MAX_TOKENS"


def test_gemini_budget_is_large_enough_for_thinking(monkeypatch):
    monkeypatch.delenv("LDB_MAX_OUTPUT_TOKENS", raising=False)
    _, _, body = GeminiProvider(api_key="k").build_request("hi")
    assert body["generationConfig"]["maxOutputTokens"] >= 32000
    monkeypatch.setenv("LDB_MAX_OUTPUT_TOKENS", "1234")
    _, _, body = GeminiProvider(api_key="k").build_request("hi")
    assert body["generationConfig"]["maxOutputTokens"] == 1234


def test_truncation_flags_for_anthropic_and_openai(lru_task):
    a = AnthropicProvider(api_key="k", transport=FakeTransport(
        {"content": [{"type": "text", "text": "x"}], "stop_reason": "max_tokens", "usage": {}}))
    assert a.complete("hi", lru_task).truncated
    o = OpenAIProvider(api_key="k", transport=FakeTransport({
        "choices": [{"message": {"content": "x"}, "finish_reason": "length"}],
        "usage": {"completion_tokens": 9, "completion_tokens_details": {"reasoning_tokens": 7}},
    }))
    c = o.complete("hi", lru_task)
    assert c.truncated and c.reasoning_tokens == 7


def test_missing_api_key_is_a_clean_error(lru_task, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        OpenAIProvider().complete("hi", lru_task)


def test_malformed_reply_is_a_clean_error(lru_task):
    p = GeminiProvider(api_key="k", transport=FakeTransport({"error": "nope"}))
    with pytest.raises(ProviderError):
        p.complete("hi", lru_task)


def test_aliases_and_model_override(monkeypatch):
    monkeypatch.delenv("LDB_ANTHROPIC_MODEL", raising=False)
    assert make_provider("claude").name == "anthropic"
    assert make_provider("ChatGPT").name == "openai"
    assert make_provider("gemini", "gemini-x").model == "gemini-x"
    monkeypatch.setenv("LDB_OPENAI_MODEL", "from-env")
    assert make_provider("openai").model == "from-env"
    with pytest.raises(ValueError):
        make_provider("nope")


class FlakyTransport:
    """Fails with the given errors first, then returns the reply."""

    def __init__(self, errors, reply):
        self.errors, self.reply, self.calls = list(errors), reply, 0

    def __call__(self, url, headers, body):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return self.reply


GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]}


def test_retries_temporary_overload_then_succeeds(lru_task, monkeypatch):
    monkeypatch.setenv("LDB_RETRY_DELAYS", "1,2,3")
    slept = []
    overload = ProviderError("HTTP 503: high demand", status=503, retryable=True)
    t = FlakyTransport([overload, overload], GEMINI_OK)
    p = GeminiProvider(api_key="k", transport=t, sleep=slept.append)
    assert p.complete("hi", lru_task).text == "ok"
    assert t.calls == 3 and slept == [1.0, 2.0] and p.retries_used == 2


def test_gives_up_after_all_retries(lru_task, monkeypatch):
    monkeypatch.setenv("LDB_RETRY_DELAYS", "0,0")
    errs = [ProviderError("HTTP 503: busy", status=503, retryable=True) for _ in range(3)]
    p = GeminiProvider(api_key="k", transport=FlakyTransport(errs, GEMINI_OK), sleep=lambda s: None)
    with pytest.raises(ProviderError, match="after 2 retries"):
        p.complete("hi", lru_task)


def test_no_retry_when_account_has_no_credit(lru_task, monkeypatch):
    monkeypatch.setenv("LDB_RETRY_DELAYS", "0,0")
    from llm_diff_bench.providers import _is_retryable
    assert not _is_retryable(429, '{"error": {"type": "insufficient_quota"}}')
    assert _is_retryable(429, '{"error": {"type": "rate_limit_exceeded"}}')
    assert _is_retryable(503, "high demand") and not _is_retryable(401, "bad key")
    no_credit = ProviderError("HTTP 429: insufficient_quota", status=429, retryable=False)
    t = FlakyTransport([no_credit], GEMINI_OK)
    with pytest.raises(ProviderError):
        GeminiProvider(api_key="k", transport=t, sleep=lambda s: None).complete("hi", lru_task)
    assert t.calls == 1
