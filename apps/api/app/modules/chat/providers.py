from typing import Literal, Protocol
import httpx

from app.core.config import Settings


class ProviderConfigError(RuntimeError):
    """Raised when CHAT_PROVIDER is invalid or required credentials are missing."""


class ProviderUnavailableError(RuntimeError):
    """Raised when the selected model provider cannot be reached, times out, or fails."""


class ChatProvider(Protocol):
    name: Literal["ollama", "gemini"]

    def generate_json(self, system_prompt: str, user_prompt: str) -> str: ...

    def generate_text(self, system_prompt: str, user_prompt: str) -> str: ...


class OllamaProvider:
    name: Literal["ollama", "gemini"] = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _chat(self, system_prompt: str, user_prompt: str, as_json: bool) -> str:
        payload: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": 0},
        }
        if as_json:
            payload["format"] = "json"

        try:
            response = httpx.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailableError(
                f"Ollama request failed ({self.base_url}): {exc}"
            ) from exc

        content = (data.get("message") or {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailableError("Ollama returned an empty response.")
        return content.strip()

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        return self._chat(system_prompt, user_prompt, as_json=True)

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        return self._chat(system_prompt, user_prompt, as_json=False)


class GeminiProvider:
    name: Literal["ollama", "gemini"] = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def _api_error_message(self, response: httpx.Response) -> str:
        try:
            message = (response.json().get("error") or {}).get("message")
        except ValueError:
            message = None
        text = message if isinstance(message, str) and message else "no error details returned"
        return text.replace(self.api_key, "[redacted]")[:300]

    def _generate(self, system_prompt: str, user_prompt: str, as_json: bool) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        generation_config: dict = {"temperature": 0}
        if as_json:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }

        try:
            # The key goes in a header, never in the URL, so it cannot appear in
            # exception messages, logs, or API error responses.
            response = httpx.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderUnavailableError(
                f"Gemini request failed (HTTP {exc.response.status_code}, "
                f"model '{self.model}'): {self._api_error_message(exc.response)}"
            ) from None
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailableError(
                f"Gemini request failed: {type(exc).__name__}"
            ) from None

        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
        if not text:
            raise ProviderUnavailableError("Gemini returned an empty response.")
        return text

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        return self._generate(system_prompt, user_prompt, as_json=True)

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        return self._generate(system_prompt, user_prompt, as_json=False)

    def search_web(self, system_prompt: str, user_prompt: str) -> tuple[str, list[dict[str, str]]]:
        """Answer from Gemini Google Search. Returns the reply and the pages it used."""
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0},
        }
        try:
            response = httpx.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderUnavailableError(
                f"Gemini request failed (HTTP {exc.response.status_code}, "
                f"model '{self.model}'): {self._api_error_message(exc.response)}"
            ) from None
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailableError(
                f"Gemini request failed: {type(exc).__name__}"
            ) from None

        candidates = data.get("candidates") or []
        candidate = candidates[0] if candidates else {}
        parts = ((candidate.get("content") or {}).get("parts") or [])
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
        if not text:
            raise ProviderUnavailableError("Gemini returned an empty response.")

        sources: list[dict[str, str]] = []
        seen: set[str] = set()
        chunks = (candidate.get("groundingMetadata") or {}).get("groundingChunks") or []
        for chunk in chunks:
            web = chunk.get("web") or {}
            uri = web.get("uri")
            title = web.get("title") or uri
            if not isinstance(uri, str) or not uri.startswith("http") or uri in seen:
                continue
            seen.add(uri)
            sources.append({"title": str(title), "url": uri})
        return text, sources


def get_provider(cfg: Settings) -> ChatProvider:
    provider_name = cfg.chat_provider.strip().lower()
    if provider_name == "ollama":
        return OllamaProvider(
            base_url=cfg.ollama_base_url,
            model=cfg.ollama_model,
            timeout=cfg.chat_timeout_seconds,
        )
    if provider_name == "gemini":
        if not cfg.gemini_api_key.strip():
            raise ProviderConfigError(
                "CHAT_PROVIDER is set to 'gemini', but GEMINI_API_KEY is missing."
            )
        return GeminiProvider(
            api_key=cfg.gemini_api_key.strip(),
            model=cfg.gemini_model,
            timeout=cfg.chat_timeout_seconds,
        )
    raise ProviderConfigError(
        f"Unsupported CHAT_PROVIDER '{cfg.chat_provider}'. Expected 'ollama' or 'gemini'."
    )
