import pytest
import requests

from shopper import llm
from shopper.llm import LLMClient, LLMError, QuotaExceededError

ENV_VARS = (
    "SHOPPER_PROVIDER",
    "FREEINFERENCE_API_KEY",
    "ZAI_API_KEY",
    "SHOPPER_MODEL",
    "SHOPPER_BASE_URL",
    "SHOPPER_REASONING_EFFORT",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


class FakeResponse:
    def __init__(self, status_code=200, body=None, text=""):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._body = body
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def reply(content):
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def test_defaults_to_freeinference_glm(monkeypatch):
    monkeypatch.setenv("FREEINFERENCE_API_KEY", "hyi-test")
    client = LLMClient.from_env()
    assert client.provider.name == "freeinference"
    assert client.model == "glm-5.3-flash"
    assert client.chat_url == "https://freeinference.org/v1/chat/completions"


def test_zai_backup_uses_its_own_key_and_address(monkeypatch):
    monkeypatch.setenv("SHOPPER_PROVIDER", "zai")
    monkeypatch.setenv("ZAI_API_KEY", "zai-test")
    client = LLMClient.from_env()
    assert client.provider.label == "Z.ai"
    assert client.api_key == "zai-test"
    assert client.model == "glm-5.3-flash"
    assert client.chat_url == "https://api.z.ai/api/paas/v4/chat/completions"


def test_missing_key_names_the_variable(monkeypatch):
    with pytest.raises(LLMError, match="FREEINFERENCE_API_KEY"):
        LLMClient.from_env()


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("SHOPPER_PROVIDER", "openrouter")
    with pytest.raises(LLMError, match="not supported"):
        LLMClient.from_env()


def test_complete_sends_openai_payload_and_strips_think_block(monkeypatch):
    monkeypatch.setenv("FREEINFERENCE_API_KEY", "hyi-test")
    monkeypatch.setenv("SHOPPER_REASONING_EFFORT", "low")
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, json=json)
        return FakeResponse(body=reply("<think>hmm</think>\nNice pick."))

    monkeypatch.setattr(llm.requests, "post", fake_post)
    client = LLMClient.from_env()
    assert client.complete(system_prompt="sys", user_prompt="hi") == "Nice pick."
    assert sent["url"] == "https://freeinference.org/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer hyi-test"
    assert sent["json"]["model"] == "glm-5.3-flash"
    assert sent["json"]["reasoning_effort"] == "low"
    assert sent["json"]["messages"][0] == {"role": "system", "content": "sys"}


def test_reasoning_effort_is_left_out_by_default(monkeypatch):
    monkeypatch.setenv("FREEINFERENCE_API_KEY", "hyi-test")
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(json=json)
        return FakeResponse(body=reply("ok"))

    monkeypatch.setattr(llm.requests, "post", fake_post)
    LLMClient.from_env().complete(system_prompt="s", user_prompt="u", model="qwen3.6-35b")
    assert "reasoning_effort" not in sent["json"]
    assert sent["json"]["model"] == "qwen3.6-35b"


def test_429_raises_quota_notice(monkeypatch):
    monkeypatch.setenv("FREEINFERENCE_API_KEY", "hyi-test")
    monkeypatch.setattr(
        llm.requests, "post", lambda *a, **k: FakeResponse(429, text="quota")
    )
    with pytest.raises(QuotaExceededError, match="SHOPPER_PROVIDER=zai"):
        LLMClient.from_env().complete(system_prompt="s", user_prompt="u")


def test_other_http_errors_and_network_errors(monkeypatch):
    monkeypatch.setenv("FREEINFERENCE_API_KEY", "hyi-test")
    monkeypatch.setattr(
        llm.requests, "post", lambda *a, **k: FakeResponse(503, text="no provider")
    )
    with pytest.raises(LLMError, match="HTTP 503") as info:
        LLMClient.from_env().complete(system_prompt="s", user_prompt="u")
    assert not isinstance(info.value, QuotaExceededError)

    def boom(*a, **k):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(llm.requests, "post", boom)
    with pytest.raises(LLMError, match="Could not reach FreeInference"):
        LLMClient.from_env().complete(system_prompt="s", user_prompt="u")


def test_empty_content_is_an_error(monkeypatch):
    monkeypatch.setenv("FREEINFERENCE_API_KEY", "hyi-test")
    monkeypatch.setattr(
        llm.requests, "post", lambda *a, **k: FakeResponse(body=reply(None))
    )
    with pytest.raises(LLMError, match="empty"):
        LLMClient.from_env().complete(system_prompt="s", user_prompt="u")


def test_pydantic_model_uses_the_same_provider_and_model(monkeypatch):
    monkeypatch.setenv("SHOPPER_PROVIDER", "zai")
    monkeypatch.setenv("ZAI_API_KEY", "zai-test")
    client = LLMClient.from_env()
    model = client.pydantic_model()
    assert model.model_name == "glm-5.3-flash"
    assert str(model.client.base_url).rstrip("/") == "https://api.z.ai/api/paas/v4"
    assert client.pydantic_model("glm-other").model_name == "glm-other"
    assert client.pydantic_settings() is None
    assert client.prices() == (0.15, 0.50)
