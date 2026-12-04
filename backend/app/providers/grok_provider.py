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


class GrokProvider(ModelProvider):
    name = "grok"
    label = "Grok (xAI)"

    def available(self) -> tuple[bool, str | None]:
        settings = get_settings()
        if not settings.xai_api_key:
            return False, "XAI_API_KEY not set"
        return True, None

    def chat(self, system_prompt: str, messages: list[ChatMessage], model: str | None = None) -> ChatResult:
        system_prompt, messages = cloud_payload("grok", system_prompt, messages)
        from openai import OpenAI  # xAI Grok exposes an OpenAI-compatible endpoint

        settings = get_settings()
        transport = httpx.Client(follow_redirects=False, trust_env=False)
        try:
            client = OpenAI(api_key=settings.xai_api_key, base_url="https://api.x.ai/v1", max_retries=0, http_client=transport)
            with model_dispatch("grok", settings.xai_model, cloud_text=messages[0].content) as dispatch_timeout:
                response = client.chat.completions.create(
                    timeout=dispatch_timeout,
                    model=settings.xai_model,
                    messages=[{"role": "system", "content": system_prompt}]
                    + [{"role": m.role, "content": m.content} for m in messages],
                )
                raw = response.choices[0].message.content or ""
                return split_reasoning_and_answer(raw)
        finally:
            transport.close()
