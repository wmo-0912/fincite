# Web Model Settings

## User Flow

1. Click “模型设置” in the top-right corner.
2. Enter a platform name and its OpenAI-compatible Base URL.
3. Enter the platform API Key.
4. Use “读取模型列表” to call the platform's `/models` endpoint and select
   primary and fallback model IDs from the resulting drop-downs.
5. Use “加密保存” to persist the platform configuration.

When a platform does not expose a usable model list, switch either model field to
“手动输入” and enter the exact model ID accepted by that platform.

After saving a platform, the main question composer also shows an “回答模型”
drop-down. It contains the configured primary/fallback models plus models
returned by the platform and can be changed per question. The selected model is
sent with the question; the configured fallback remains available if that model
fails.

The model-list and connection-test buttons use the values currently in the form,
so it is not necessary to save the Key before testing. If the Key field is left
empty, a previously saved configuration can still be tested, but changing its
Base URL requires entering the Key again. The browser never receives a saved
plaintext key.

If an open-ended question is submitted without a key, the backend returns the
structured SSE code `MODEL_NOT_CONFIGURED`; the web client opens the model
settings dialog automatically instead of only showing an error string.

## Storage

- MySQL table: `model_settings`
- Owner: current HttpOnly anonymous session
- Cipher: AES-256-GCM
- Associated data: session identifier
- Stored fields: ciphertext, 12-byte nonce and key fingerprint
- Plaintext API keys are never stored in MySQL or returned by the API.

The encryption master secret comes from the ignored local `.env`:

```text
MODEL_SETTINGS_ENCRYPTION_KEY=long-random-secret
```

Do not commit this value. Change it before production.

## Resolution Order

For an open-ended question:

1. Use the encrypted model setting for the current browser session.
2. If absent, optionally fall back to server environment configuration.
3. If neither exists, return “请先在模型设置中配置 API Key”.

The optional server environment configuration remains as a fallback. The
default examples are Qwen-compatible, but they can point to any
OpenAI-compatible provider. Deterministic metric, forecast, share and
contribution questions do not need a model key.

## API

```text
GET    /api/v1/model-settings
PUT    /api/v1/model-settings
DELETE /api/v1/model-settings
GET    /api/v1/model-settings/models  (deprecated stored-config probe)
POST   /api/v1/model-settings/models  (probe current form values)
POST   /api/v1/model-settings/test
```

Example probe body:

```json
{
  "base_url": "https://platform.example.com/v1",
  "api_key": "sk-example",
  "primary_model": "chat-model",
  "fallback_model": "chat-model-backup"
}
```

## Security Boundaries

- Key input uses `type=password`.
- Saved keys are displayed only as an encrypted fingerprint.
- Keys are not written to localStorage.
- Keys are not returned in `/ask` responses or logs.
- Public model endpoints require HTTPS; credentials and URL fragments are
  rejected.
- Loopback, private, link-local and reserved addresses are blocked unless
  `ALLOW_PRIVATE_MODEL_ENDPOINTS=true` is explicitly set for local development.
- A saved Key is never sent to a newly entered Base URL without re-entering the
  Key.
- Session isolation prevents another browser session from resolving the key.
