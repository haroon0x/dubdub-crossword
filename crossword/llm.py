"""LLM layer: OpenCode provider HTTP client plus a JSON helper.

Default provider: OpenCode (OpenAI-compatible chat completions API), using a
free DeepSeek model. No OpenCode harness or CLI is involved.

Environment:
    OPENCODE_API_KEY    API key from https://opencode.ai/console
    LLM_MODEL           default: opencode/deepseek-v4.1-flash-free
    OPENCODE_BASE_URL   default: https://opencode.ai/inference/openai/v1
    OPENCODE_ORG_ID     optional x-opencode-org-id header
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Protocol

DEFAULT_OPENCODE_MODEL = "opencode/deepseek-v4.1-flash-free"
DEFAULT_OPENCODE_BASE_URL = "https://opencode.ai/inference/openai/v1"

FREE_OPENCODE_MODELS = (
    "opencode/deepseek-v4.1-flash-free",
    "opencode/crux-alpha-free",
    "opencode/flint-v1.1-free",
    "opencode/mimo-v2.6-flash-free",
    "opencode/muse-ember-1.1-free",
    "opencode/nemotron-3.5-lightning-free",
    "opencode/nemotron-3.5-super-vl-free",
    "opencode/big-pickle",
)


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    """Minimal interface every LLM backend must provide."""

    def complete(self, system: str, prompt: str, *, purpose: str = "call") -> str:
        """Return the raw reply text for one system+user prompt."""
        ...


def extract_json(text: str) -> Any:
    """Parse a JSON object from a model reply, tolerating prose or code fences."""
    if isinstance(text, (dict, list)):
        return text
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except Exception:
        pass
    for start in [m.start() for m in re.finditer(r"[\[{]", cleaned)]:
        stack, in_str, esc = [], False, False
        for i in range(start, len(cleaned)):
            ch = cleaned[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch in "[{":
                stack.append(ch)
            elif ch in "]}":
                if not stack:
                    break
                stack.pop()
                if not stack:
                    try:
                        return json.loads(cleaned[start : i + 1])
                    except Exception:
                        break
    raise ValueError(f"no JSON found in reply: {cleaned[:200]!r}")


def api_model_id(model: str) -> str:
    """Strip the OpenCode provider prefix: opencode/deepseek-... -> deepseek-..."""
    return model.split("/", 1)[1] if model.startswith("opencode/") else model


class OpenCodeLLM:
    """OpenAI-compatible HTTP client for the OpenCode provider."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        *,
        org_id: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 4000,
        timeout_s: float = 120.0,
        retries: int = 2,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.environ.get("OPENCODE_API_KEY", "")
        self.model = model or os.environ.get("LLM_MODEL", DEFAULT_OPENCODE_MODEL)
        self.base_url = (base_url or os.environ.get("OPENCODE_BASE_URL", DEFAULT_OPENCODE_BASE_URL)).rstrip("/")
        self.org_id = org_id if org_id is not None else os.environ.get("OPENCODE_ORG_ID", "")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.retries = retries

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "User-Agent": "opencode/2.6.4"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.org_id:
            headers["x-opencode-org-id"] = self.org_id
        return headers

    def _body(self, system: str, prompt: str) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if system.strip():
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return {
            "model": api_model_id(self.model),
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

    def complete(self, system: str, prompt: str, *, purpose: str = "call") -> str:
        if not self.api_key:
            raise LLMError(
                "OPENCODE_API_KEY is not set. Create a key at https://opencode.ai/console "
                "and export it before running."
            )
        url = self.base_url + "/chat/completions"
        payload = json.dumps(self._body(system, prompt)).encode("utf-8")
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(url, data=payload, headers=self._headers(), method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    data = json.load(resp)
                choices = data.get("choices") or []
                if not choices:
                    raise LLMError(f"OpenCode reply had no choices: {str(data)[:200]}")
                message = choices[0].get("message") or {}
                content = message.get("content") or ""
                if isinstance(content, list):
                    content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
                if not content.strip():
                    raise LLMError("OpenCode reply had empty content")
                return content
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "ignore")[:400]
                if e.code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    last = LLMError(f"OpenCode HTTP {e.code}: {detail}")
                    time.sleep(2 * (attempt + 1))
                    continue
                raise LLMError(f"OpenCode HTTP {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = e
                if attempt < self.retries:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise LLMError(f"OpenCode request failed: {e}") from e
        raise LLMError(f"OpenCode request failed after retries: {last}")


class OpenAICompatLLM:
    """Alias kept for the earlier scaffold name."""

    def __init__(self, api_key: str, model: str, base_url: str = DEFAULT_OPENCODE_BASE_URL) -> None:
        self._client = OpenCodeLLM(api_key=api_key, model=model, base_url=base_url)

    def complete(self, system: str, prompt: str, *, purpose: str = "call") -> str:
        return self._client.complete(system, prompt, purpose=purpose)


def build_default_llm() -> LLMClient:
    """Create the configured backend from environment variables."""
    backend = os.environ.get("LLM_BACKEND", "opencode").lower()
    if backend in ("opencode", "openai"):
        return OpenCodeLLM()
    raise ValueError(f"unknown LLM_BACKEND: {backend}")


def ask_json(llm: LLMClient, system: str, prompt: str, *, purpose: str = "json") -> Any:
    """Call the LLM and parse its reply as JSON."""
    return extract_json(llm.complete(system, prompt, purpose=purpose))


if __name__ == "__main__":
    llm = build_default_llm()
    reply = llm.complete("Return only JSON.", 'Reply with only {"ok": true}')
    print(reply)
    print(extract_json(reply))
