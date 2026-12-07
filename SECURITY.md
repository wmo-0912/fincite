# Security

## Secrets

- Never commit `.env`, API keys, database passwords or session data.
- `.env.example` contains placeholders only.
- `docker compose config` expands secrets from `.env`; do not publish its full
  terminal output.
- Rotate any API key that was copied into a public issue, chat or log.

## Data

- Raw PDFs, models, generated indexes and MySQL exports stay under the project's
  D-drive directories and are not tracked by Git.
- Only public annual reports are ingested.
- Do not add private student, employee or customer data.

## API

- Use `RAG_API_TOKEN` and `RAG_RATE_LIMIT` before exposing the service publicly.
- Restrict CORS to the deployed origin.
- Keep model keys server-side.
- Conversation access uses an HttpOnly anonymous session cookie.
- User model keys are AES-GCM encrypted in MySQL and bound to the current session.
- Never expose the `MODEL_SETTINGS_ENCRYPTION_KEY` master secret.
- Model Base URLs must be HTTP(S), cannot contain embedded credentials or
  fragments, and public endpoints must use HTTPS.
- Private, loopback and link-local model endpoints are blocked by default to
  reduce SSRF exposure. `ALLOW_PRIVATE_MODEL_ENDPOINTS=true` is only for trusted
  local development.
- A saved model Key is not sent to a changed Base URL unless the user re-enters
  the Key.

## Citations

- Evidence IDs must belong to the current request.
- Page numbers come from chunk metadata.
- Claims without valid evidence are rejected.
- Numeric values are checked against their cited evidence.

## Reporting

If a weakness is found, remove the exposed secret first, then add a regression
test or validator before restoring the service.
