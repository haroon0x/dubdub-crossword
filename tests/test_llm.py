"""Offline tests for the LLM layer (HTTP mocked, no network)."""

import json
import urllib.request

import pytest

from crossword.llm import (
    DEFAULT_OPENCODE_BASE_URL,
    DEFAULT_OPENCODE_MODEL,
    LLMError,
    OpenCodeLLM,
    api_model_id,
    build_default_llm,
    extract_json,
)


def test_extract_json_plain_and_fenced():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert extract_json('Here: {"a": {"b": [1, 2]}} thanks') == {"a": {"b": [1, 2]}}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_model_id_strips_provider_prefix():
    assert api_model_id("opencode/deepseek-v4.1-flash-free") == "deepseek-v4.1-flash-free"
    assert api_model_id("deepseek-v4.1-flash-free") == "deepseek-v4.1-flash-free"


def test_default_backend_is_opencode():
    client = build_default_llm()
    assert isinstance(client, OpenCodeLLM)
    assert client.model == DEFAULT_OPENCODE_MODEL
    assert client.base_url == DEFAULT_OPENCODE_BASE_URL


def test_open_code_request_shape_and_parse(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b""

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode())
        payload = {"choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}]}
        return _JsonResponse(payload)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = OpenCodeLLM(api_key="oc_sk_test", model="opencode/deepseek-v4.1-flash-free")
    reply = client.complete("system prompt", "user prompt")

    assert reply == '{"ok": true}'
    assert captured["url"] == "https://opencode.ai/inference/openai/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer oc_sk_test"
    assert captured["body"]["model"] == "deepseek-v4.1-flash-free"
    assert captured["body"]["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user prompt"},
    ]


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    client = OpenCodeLLM(api_key="")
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
