"""Configurable LLM provider interface (OpenAI | Gemini | Mock). All prompts pass through redaction first."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol, Callable
from app.security.redaction import redact_secrets


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLMProvider(Protocol):
    def complete(self, system: str, user: str, json_mode: bool = False) -> LLMResponse: ...


def _approx_tokens(s: str) -> int:
    return max(1, len(s) // 4)


class MockProvider:
    """Deterministic provider for tests: `responder(system, user)` returns the text."""
    def __init__(self, responder: Callable[[str, str], str]):
        self.responder, self.calls = responder, []

    def complete(self, system: str, user: str, json_mode: bool = False) -> LLMResponse:
        self.calls.append((system, user))
        out = self.responder(system, user)
        return LLMResponse(out, _approx_tokens(system + user), _approx_tokens(out))


class OpenAIProvider:
    def __init__(self, api_key: str, model: str, timeout: int):
        from openai import OpenAI
        self.client, self.model, self.timeout = OpenAI(api_key=api_key, timeout=timeout), model, timeout

    def complete(self, system: str, user: str, json_mode: bool = False) -> LLMResponse:
        user, _ = redact_secrets(user)
        kw = {"response_format": {"type": "json_object"}} if json_mode else {}
        r = self.client.chat.completions.create(
            model=self.model, temperature=0,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kw)
        u = r.usage
        return LLMResponse(r.choices[0].message.content or "", u.prompt_tokens, u.completion_tokens)


class GeminiProvider:
    def __init__(self, api_key: str, model: str, timeout: int):
        import google.generativeai as genai
        genai.configure(api_key=api_key.strip(), transport="rest")
        self.model, self.timeout = genai.GenerativeModel(model), timeout

    def complete(self, system: str, user: str, json_mode: bool = False) -> LLMResponse:
        user, _ = redact_secrets(user)
        cfg = {"temperature": 0, **({"response_mime_type": "application/json"} if json_mode else {})}
        r = self.model.generate_content(f"{system}\n\n{user}", generation_config=cfg,
                                        request_options={"timeout": self.timeout})
        m = r.usage_metadata
        return LLMResponse(r.text, m.prompt_token_count, m.candidates_token_count)


def build_provider(name: str, env: dict) -> LLMProvider:
    if name == "openai":
        return OpenAIProvider(env["OPENAI_API_KEY"], env.get("OPENAI_MODEL", "gpt-4o-mini"), int(env.get("LLM_TIMEOUT_SECONDS", 30)))
    if name == "gemini":
        return GeminiProvider(env["GEMINI_API_KEY"], env.get("GEMINI_MODEL", "gemini-1.5-flash"), int(env.get("LLM_TIMEOUT_SECONDS", 30)))
    raise ValueError("use MockProvider directly for tests; set LLM_PROVIDER=openai|gemini")
