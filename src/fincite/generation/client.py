"""OpenAI-compatible client for the Qwen platform."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from openai import OpenAI

from fincite.config import Settings


class ModelNotConfigured(RuntimeError):
    """Raised when the Qwen API key is missing."""


class ModelCallError(RuntimeError):
    """Raised when both configured models fail."""


@dataclass(frozen=True, slots=True)
class GeneratedJSON:
    payload: dict[str, Any]
    model: str


class QwenGateway:
    def __init__(self, settings: Settings, *, client: Any | None = None) -> None:
        if not settings.qwen_api_key and client is None:
            raise ModelNotConfigured("QWEN_API_KEY is not configured")
        self.settings = settings
        self.client = client or OpenAI(
            api_key=settings.qwen_api_key,
            base_url=settings.qwen_base_url,
            timeout=settings.qwen_timeout_seconds,
            max_retries=1,
        )

    def complete_json(self, *, system: str, user: str) -> GeneratedJSON:
        errors: list[str] = []
        for model in (
            self.settings.qwen_primary_model,
            self.settings.qwen_fallback_model,
        ):
            try:
                response = self.client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=0,
                    max_tokens=self.settings.qwen_max_output_tokens,
                    response_format={"type": "json_object"},
                )
                content = response.choices[0].message.content or ""
                payload = json.loads(content)
                if not isinstance(payload, dict):
                    raise ValueError("model response must be a JSON object")
                return GeneratedJSON(payload=payload, model=model)
            except Exception as exc:  # provider SDK errors vary by version
                errors.append(f"{model}: {type(exc).__name__}: {exc}")
        raise ModelCallError("all configured Qwen models failed: " + " | ".join(errors))
