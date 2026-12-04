import json
from collections.abc import Iterator

import httpx

from app.config import get_settings
from app.providers.base import (
    ChatMessage,
    ChatResult,
    ModelProvider,
    model_dispatch,
    split_reasoning_and_answer,
)
from app.services.permission_center import CloudAuthorizationError, require_local_model_endpoint


def _resource_options(settings) -> dict:
    options = {}
    if settings.ollama_num_ctx is not None:
        options["options"] = {"num_ctx": settings.ollama_num_ctx}
    if settings.ollama_keep_alive_seconds is not None:
        options["keep_alive"] = f"{settings.ollama_keep_alive_seconds}s"
    return options


class OllamaProvider(ModelProvider):
    name = "ollama"
    label = "Local (Ollama)"

    def available(self) -> tuple[bool, str | None]:
        settings = get_settings()
        try:
            require_local_model_endpoint(settings.ollama_base_url)
            resp = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=1.5, trust_env=False, follow_redirects=False)
            if resp.status_code == 200:
                return True, None
            return False, f"Ollama responded with status {resp.status_code}"
        except (httpx.HTTPError, CloudAuthorizationError):
            return False, "Ollama not reachable (is it running locally?)"

    def chat(self, system_prompt: str, messages: list[ChatMessage], model: str | None = None) -> ChatResult:
        settings = get_settings()
        require_local_model_endpoint(settings.ollama_base_url)
        payload = {
            "model": model or settings.ollama_model,
            "messages": [{"role": "system", "content": system_prompt}]
            + [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            **_resource_options(settings),
        }
        with model_dispatch("ollama", model or settings.ollama_model) as dispatch_timeout:
            resp = httpx.post(
                f"{settings.ollama_base_url}/api/chat", json=payload, timeout=min(dispatch_timeout, settings.local_model_timeout_seconds), trust_env=False, follow_redirects=False
            )
            resp.raise_for_status()
            raw = resp.json().get("message", {}).get("content", "")
            return split_reasoning_and_answer(raw)


    def stream_chat(self, system_prompt: str, messages: list[ChatMessage], model: str | None = None) -> Iterator[str]:
        """Real token-level streaming via Ollama's `stream: true`, which returns
        newline-delimited JSON objects, each carrying the next content fragment."""
        settings = get_settings()
        require_local_model_endpoint(settings.ollama_base_url)
        payload = {
            "model": model or settings.ollama_model,
            "messages": [{"role": "system", "content": system_prompt}]
            + [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            **_resource_options(settings),
        }
        with model_dispatch("ollama", model or settings.ollama_model, operation="stream") as dispatch_timeout:
            with httpx.stream(
                "POST", f"{settings.ollama_base_url}/api/chat", json=payload, timeout=min(dispatch_timeout, settings.local_model_timeout_seconds), trust_env=False, follow_redirects=False
            ) as resp:
                resp.raise_for_status()
                done = False
                for line in resp.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    from app.providers.base import check_execution_deadline
                    check_execution_deadline()
                    if chunk.get("error"):
                        raise RuntimeError("Local model stream reported an error")
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        yield piece
                    if chunk.get("done") is True:
                        done = True
                        break
                if not done:
                    raise RuntimeError("Local model stream ended without a terminal marker")
