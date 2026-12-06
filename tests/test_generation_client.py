from types import SimpleNamespace

import pytest

from fincite.generation.client import ModelCallError, QwenGateway


class FallbackCompletions:
    def __init__(self, primary_model: str) -> None:
        self.primary_model = primary_model

    def create(self, **kwargs):
        if kwargs["model"] == self.primary_model:
            raise RuntimeError("primary unavailable")
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="{}")
                )
            ]
        )


def test_gateway_falls_back_to_secondary_model(settings_factory) -> None:
    settings = settings_factory(qwen_api_key="test")
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=FallbackCompletions(settings.qwen_primary_model)
        )
    )
    gateway = QwenGateway(settings, client=client)
    result = gateway.complete_json(system="system", user="user")
    assert result.model == settings.qwen_fallback_model


def test_gateway_reports_both_model_failures(settings_factory) -> None:
    class BrokenCompletions:
        def create(self, **kwargs):
            raise RuntimeError("provider down")

    settings = settings_factory(qwen_api_key="test")
    client = SimpleNamespace(chat=SimpleNamespace(completions=BrokenCompletions()))
    gateway = QwenGateway(settings, client=client)
    with pytest.raises(ModelCallError):
        gateway.complete_json(system="system", user="user")


def test_gateway_retries_without_json_response_format(settings_factory) -> None:
    class ModeFallbackCompletions:
        def __init__(self) -> None:
            self.calls = 0

        def create(self, **kwargs):
            self.calls += 1
            content = "" if "response_format" in kwargs else '{"refused": true, "claims": []}'
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
            )

    settings = settings_factory(qwen_api_key="test")
    completions = ModeFallbackCompletions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    result = QwenGateway(settings, client=client).complete_json(system="s", user="u")
    assert result.payload["refused"] is True
    assert completions.calls == 2
