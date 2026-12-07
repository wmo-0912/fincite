from dataclasses import replace

from fastapi.testclient import TestClient
from starlette.requests import Request

from fincite.api.app import _resolve_model_credential, app
from fincite.config import get_settings
from fincite.security.secrets import SecretCipher
from fincite.storage.model_settings import ModelSettingRecord


class FakeSettingsStore:
    def __init__(self) -> None:
        self.record = None

    def get(self, owner_key: str):
        return self.record

    def upsert(self, record) -> None:
        self.record = record

    def delete(self, owner_key: str) -> None:
        self.record = None


def test_web_model_settings_support_custom_platform_and_hide_key() -> None:
    store = FakeSettingsStore()
    app.state.model_settings_store = store
    app.state.secret_cipher = SecretCipher("test-master-secret-long-enough")
    client = TestClient(app)
    try:
        response = client.put(
            "/api/v1/model-settings",
            json={
                "provider_name": "Company Gateway",
                "base_url": "https://8.8.8.8/v1",
                "api_key": "sk-user-secret",
                "primary_model": "custom-primary",
                "fallback_model": "custom-fallback",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["provider_name"] == "Company Gateway"
        assert data["base_url"] == "https://8.8.8.8/v1"
        assert "sk-user-secret" not in response.text
        assert data["masked_api_key"].startswith("已加密")
        assert store.record.encrypted_api_key != b"sk-user-secret"

        fetched = client.get("/api/v1/model-settings").json()
        assert fetched["primary_model"] == "custom-primary"
        assert "sk-user-secret" not in str(fetched)
    finally:
        app.state.model_settings_store = None
        app.state.secret_cipher = None


def test_model_probe_uses_unsaved_form_fields(monkeypatch) -> None:
    captured = {}

    class FakeGateway:
        def __init__(self, credential) -> None:
            captured["credential"] = credential

        def list_models(self) -> list[str]:
            return ["provider-main", "provider-backup"]

    monkeypatch.setattr("fincite.api.app.QwenGateway", FakeGateway)
    app.state.settings = replace(get_settings(), qwen_api_key="")
    client = TestClient(app)

    response = client.post(
        "/api/v1/model-settings/models",
        json={
            "base_url": "https://8.8.8.8/v1",
            "api_key": "sk-unsaved-secret",
            "primary_model": "provider-main",
            "fallback_model": "provider-backup",
        },
    )

    assert response.status_code == 200
    assert response.json() == ["provider-main", "provider-backup"]
    credential = captured["credential"]
    assert credential.base_url == "https://8.8.8.8/v1"
    assert credential.api_key == "sk-unsaved-secret"
    assert "sk-unsaved-secret" not in response.text


def test_model_probe_returns_actionable_error_without_key() -> None:
    app.state.settings = replace(get_settings(), qwen_api_key="")
    app.state.model_settings_store = FakeSettingsStore()
    app.state.secret_cipher = SecretCipher("test-master-secret-long-enough")
    client = TestClient(app)
    try:
        response = client.post(
            "/api/v1/model-settings/models",
            json={
                "base_url": "https://8.8.8.8/v1",
                "api_key": "",
                "primary_model": "provider-main",
                "fallback_model": "provider-backup",
            },
        )
    finally:
        app.state.model_settings_store = None
        app.state.secret_cipher = None

    assert response.status_code == 422
    assert "请先输入 API Key" in response.json()["detail"]
    assert "Internal Server Error" not in response.text


def test_model_probe_does_not_send_saved_key_to_changed_url() -> None:
    cipher = SecretCipher("test-master-secret-long-enough")
    session_id = "saved-session"
    encrypted = cipher.encrypt(
        "sk-saved-secret",
        associated_data=session_id.encode("utf-8"),
    )
    store = FakeSettingsStore()
    store.record = ModelSettingRecord(
        owner_key=session_id,
        provider="Saved Provider",
        base_url="https://8.8.8.8/v1",
        primary_model="saved-primary",
        fallback_model="saved-fallback",
        encrypted_api_key=encrypted.ciphertext,
        key_nonce=encrypted.nonce,
        key_fingerprint=encrypted.fingerprint,
    )
    app.state.settings = replace(get_settings(), qwen_api_key="")
    app.state.model_settings_store = store
    app.state.secret_cipher = cipher
    client = TestClient(app)
    client.cookies.set("fincite_session", session_id)
    try:
        response = client.post(
            "/api/v1/model-settings/models",
            json={
                "base_url": "https://1.1.1.1/v1",
                "api_key": "",
                "primary_model": "saved-primary",
                "fallback_model": "saved-fallback",
            },
        )
    finally:
        app.state.model_settings_store = None
        app.state.secret_cipher = None

    assert response.status_code == 422
    assert "重新输入 API Key" in response.json()["detail"]


def test_preferred_chat_model_overrides_primary_and_keeps_fallback() -> None:
    cipher = SecretCipher("test-master-secret-long-enough")
    session_id = "chat-model-session"
    encrypted = cipher.encrypt(
        "sk-saved-secret",
        associated_data=session_id.encode("utf-8"),
    )
    store = FakeSettingsStore()
    store.record = ModelSettingRecord(
        owner_key=session_id,
        provider="Saved Provider",
        base_url="https://8.8.8.8/v1",
        primary_model="saved-primary",
        fallback_model="saved-fallback",
        encrypted_api_key=encrypted.ciphertext,
        key_nonce=encrypted.nonce,
        key_fingerprint=encrypted.fingerprint,
    )
    app.state.settings = replace(get_settings(), qwen_api_key="")
    app.state.model_settings_store = store
    app.state.secret_cipher = cipher
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/ask",
            "headers": [
                (
                    b"cookie",
                    f"fincite_session={session_id}".encode("ascii"),
                )
            ],
            "app": app,
        }
    )
    try:
        credential = _resolve_model_credential(
            request,
            preferred_model="selected-chat-model",
        )
    finally:
        app.state.model_settings_store = None
        app.state.secret_cipher = None

    assert credential.primary_model == "selected-chat-model"
    assert credential.fallback_model == "saved-fallback"
