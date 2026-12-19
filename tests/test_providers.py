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
