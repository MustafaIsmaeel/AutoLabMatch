"""Provider-agnostic LLM REST adapter (Gemini, OpenAI, Anthropic, Ollama)."""

from __future__ import annotations

from autolabmatch.config import AppConfig
from autolabmatch.discovery.http import HttpClient, HttpError


class LLMError(RuntimeError):
    """Raised when an LLM provider call fails or is misconfigured."""


class LLMClient:
    """Zero-SDK client supporting Gemini, OpenAI, Anthropic, and local Ollama."""

    def __init__(self, config: AppConfig, http: HttpClient | None = None) -> None:
        self.config = config
        self.http = http or HttpClient(timeout=45.0, max_retries=2)

    @property
    def provider(self) -> str:
        return self.config.llm_provider.lower()

    @property
    def model(self) -> str:
        return self.config.resolved_model

    def generate(self, system_prompt: str, user_prompt: str, *, temperature: float = 0.3) -> str:
        provider = self.provider
        if provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt, temperature=temperature)
        if provider == "openai":
            return self._call_openai(system_prompt, user_prompt, temperature=temperature)
        if provider == "anthropic":
            return self._call_anthropic(system_prompt, user_prompt, temperature=temperature)
        if provider == "ollama":
            return self._call_ollama(system_prompt, user_prompt, temperature=temperature)
        raise LLMError(
            f"Unsupported or offline LLM provider '{provider}'. "
            "Set AUTOLABMATCH_LLM_PROVIDER to gemini, openai, anthropic, or ollama."
        )

    def _call_gemini(self, system_prompt: str, user_prompt: str, *, temperature: float) -> str:
        api_key = self.config.gemini_api_key
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set.")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        try:
            resp = self.http.post_json(url, payload=payload, headers={"x-goog-api-key": api_key})
        except HttpError as exc:
            raise LLMError(f"Gemini request failed: {exc}") from exc

        candidates = resp.get("candidates") or []
        if not candidates:
            raise LLMError(f"Gemini returned no candidates: {resp}")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(str(p.get("text") or "") for p in parts).strip()
        if not text:
            raise LLMError("Gemini returned an empty response.")
        return text

    def _call_openai(self, system_prompt: str, user_prompt: str, *, temperature: float) -> str:
        api_key = self.config.openai_api_key
        if not api_key:
            raise LLMError("OPENAI_API_KEY is not set.")
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = self.http.post_json(
                url,
                payload=payload,
                headers={"Authorization": f"Bearer {api_key}"},
            )
        except HttpError as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc

        choices = resp.get("choices") or []
        if not choices:
            raise LLMError(f"OpenAI returned no choices: {resp}")
        text = str((choices[0].get("message") or {}).get("content") or "").strip()
        if not text:
            raise LLMError("OpenAI returned an empty response.")
        return text

    def _call_anthropic(self, system_prompt: str, user_prompt: str, *, temperature: float) -> str:
        api_key = self.config.anthropic_api_key
        if not api_key:
            raise LLMError("ANTHROPIC_API_KEY is not set.")
        url = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        try:
            resp = self.http.post_json(
                url,
                payload=payload,
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
            )
        except HttpError as exc:
            raise LLMError(f"Anthropic request failed: {exc}") from exc

        content = resp.get("content") or []
        text = "".join(
            str(block.get("text") or "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ).strip()
        if not text:
            raise LLMError("Anthropic returned an empty response.")
        return text

    def _call_ollama(self, system_prompt: str, user_prompt: str, *, temperature: float) -> str:
        base = self.config.ollama_base_url.rstrip("/")
        url = f"{base}/api/chat"
        payload = {
            "model": self.model,
            "stream": False,
            "options": {"temperature": temperature},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = self.http.post_json(url, payload=payload)
        except HttpError as exc:
            raise LLMError(f"Ollama request failed ({url}): {exc}") from exc

        text = str((resp.get("message") or {}).get("content") or "").strip()
        if not text:
            raise LLMError("Ollama returned an empty response.")
        return text
