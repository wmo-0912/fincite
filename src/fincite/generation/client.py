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
            for use_json_mode in (True, False):
                try:
                    kwargs: dict[str, Any] = {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        "temperature": 0,
                        "max_tokens": self.settings.qwen_max_output_tokens,
                    }
                    if use_json_mode:
                        kwargs["response_format"] = {"type": "json_object"}
                    response = self.client.chat.completions.create(**kwargs)
                    content = response.choices[0].message.content or ""
                    if not content.strip():
                        raise ValueError("model returned empty content")
                    payload = json.loads(_strip_code_fence(content))
                    if not isinstance(payload, dict):
                        raise ValueError("model response must be a JSON object")
                    return GeneratedJSON(payload=payload, model=model)
                except Exception as exc:  # provider SDK errors vary by version
                    mode = "json" if use_json_mode else "text-json"
                    errors.append(f"{model}[{mode}]: {type(exc).__name__}: {exc}")
        raise ModelCallError("all configured Qwen models failed: " + " | ".join(errors))


def _strip_code_fence(content: str) -> str:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text
