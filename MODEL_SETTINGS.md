# Web Model Settings

## User Flow

1. Click “模型设置” in the top-right corner.
2. Enter the Qwen API Key.
3. Select or type the primary and fallback model IDs.
4. Save the encrypted configuration.
5. Use “读取模型列表” or “测试连接”.

The browser never receives a saved plaintext key.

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

Deterministic metric, forecast, share and contribution questions do not need a
model key.

## API

```text
GET    /api/v1/model-settings
PUT    /api/v1/model-settings
DELETE /api/v1/model-settings
GET    /api/v1/model-settings/models
POST   /api/v1/model-settings/test
```

## Security Boundaries

- Key input uses `type=password`.
- Saved keys are displayed only as an encrypted fingerprint.
- Keys are not written to localStorage.
- Keys are not returned in `/ask` responses or logs.
- The editable base URL is fixed to the Qwen platform to avoid SSRF.
- Session isolation prevents another browser session from resolving the key.
