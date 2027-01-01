"""Offline tests for the LLM layer (HTTP mocked, no network)."""

import json
import urllib.request

import pytest

from crossword.llm import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LLMError,
    OpenAICompatLLM,
    build_default_llm,
    extract_json,
)


def test_extract_json_plain_and_fenced():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert extract_json('Here: {"a": {"b": [1, 2]}} thanks') == {"a": {"b": [1, 2]}}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_default_backend_uses_env_defaults(monkeypatch):
    for name in ("LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "NVIDIA_API_KEY", "OPENCODE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    client = build_default_llm()
    assert isinstance(client, OpenAICompatLLM)
    assert client.model == DEFAULT_MODEL
    assert client.base_url == DEFAULT_BASE_URL


def test_request_shape_and_parse(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["body"] = json.loads(req.data.decode())
        return _JsonResponse({"choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = OpenAICompatLLM(api_key="test_key", model="qwen/qwen4-35b-a3b", base_url="https://example.test/v1")
    reply = client.complete("system prompt", "user prompt")

    assert reply == '{"ok": true}'
    assert captured["url"] == "https://example.test/v1/chat/completions"
    assert captured["headers"]["authorization"] == "Bearer test_key"
    assert "user-agent" in captured["headers"]
    assert captured["body"]["model"] == "qwen/qwen4-35b-a3b"
    assert captured["body"]["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user prompt"},
    ]


def test_missing_api_key_raises(monkeypatch):
    for name in ("LLM_API_KEY", "NVIDIA_API_KEY", "OPENCODE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    client = OpenAICompatLLM(api_key="")
    with pytest.raises(LLMError):
        client.complete("s", "p")


class _JsonResponse:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self._payload).encode()

    def __iter__(self):
        return iter(self._payload)
