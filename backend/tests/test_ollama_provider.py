"""Resource controls preserve messages, explicit models and streaming semantics."""

import json
from contextlib import contextmanager

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.providers import ollama_provider as module
from app.providers.base import ChatMessage


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("bounded", [False, True])
def test_resource_options_preserve_both_request_paths(monkeypatch, streaming, bounded):
    settings = Settings(_env_file=None, ollama_model="default-local",
                        ollama_num_ctx=4096 if bounded else None,
                        ollama_keep_alive_seconds=120 if bounded else None)
    monkeypatch.setattr(module, "get_settings", lambda: settings)
    requests = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "REASONING: synthetic check\nANSWER: preserved"}}

        def iter_lines(self):
            yield json.dumps({"message": {"content": "preserved"}, "done": False})
            yield json.dumps({"done": True})

    def post(url, **kwargs):
        requests.append((url, kwargs))
        return Response()

    @contextmanager
    def stream(method, url, **kwargs):
        assert method == "POST"
        requests.append((url, kwargs))
        yield Response()

    monkeypatch.setattr(module.httpx, "post", post)
    monkeypatch.setattr(module.httpx, "stream", stream)
    provider = module.OllamaProvider()
    messages = [ChatMessage(role="user", content="memory and permissions must stay intact")]
    if streaming:
        assert list(provider.stream_chat("constitution and identity", messages, model="explicit-local")) == ["preserved"]
    else:
        assert provider.chat("constitution and identity", messages, model="explicit-local").text == "preserved"
    _, kwargs = requests[0]
    payload = kwargs["json"]
    assert payload["model"] == "explicit-local"
    assert payload["messages"] == [{"role": "system", "content": "constitution and identity"},
                                   {"role": "user", "content": messages[0].content}]
    assert payload["stream"] is streaming
    assert 0 < kwargs["timeout"] <= settings.local_model_timeout_seconds
    assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
    if bounded:
        assert payload["options"] == {"num_ctx": 4096}
        assert payload["keep_alive"] == "120s"
    else:
        assert "options" not in payload and "keep_alive" not in payload


@pytest.mark.parametrize("key,value", [("ollama_num_ctx", 511), ("ollama_num_ctx", 32769),
                                     ("ollama_keep_alive_seconds", -1), ("ollama_keep_alive_seconds", 3601)])
def test_invalid_resource_bounds_rejected(key, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{key: value})


def test_zero_keep_alive_is_explicit_unload_not_an_unset_value():
    settings = Settings(_env_file=None, ollama_keep_alive_seconds=0)
    assert module._resource_options(settings) == {"keep_alive": "0s"}
