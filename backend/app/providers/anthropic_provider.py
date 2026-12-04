import httpx

from app.config import get_settings
from app.providers.base import (
    ChatMessage,
    ChatResult,
    ModelProvider,
    model_dispatch,
    split_reasoning_and_answer,
)
from app.services.permission_center import cloud_payload


class AnthropicProvider(ModelProvider):
    name = "anthropic"
    label = "Claude (Anthropic)"

    def available(self) -> tuple[bool, str | None]:
        settings = get_settings()
        if not settings.anthropic_api_key:
            return False, "ANTHROPIC_API_KEY not set"
        return True, None

    def chat(self, system_prompt: str, messages: list[ChatMessage], model: str | None = None) -> ChatResult:
        system_prompt, messages = cloud_payload("anthropic", system_prompt, messages)
        import anthropic

        settings = get_settings()
        transport = httpx.Client(follow_redirects=False, trust_env=False)
        try:
            client = anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=0, http_client=transport)
            with model_dispatch("anthropic", settings.anthropic_model, cloud_text=messages[0].content) as dispatch_timeout:
                response = client.messages.create(
                    timeout=dispatch_timeout,
                    model=settings.anthropic_model,
                    max_tokens=2048,
                    system=system_prompt,
                    messages=[{"role": m.role, "content": m.content} for m in messages],
                )
                raw = "".join(block.text for block in response.content if block.type == "text")
                return split_reasoning_and_answer(raw)
        finally:
            transport.close()
