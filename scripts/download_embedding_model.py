"""Download the embedding model to the configured D-drive model directory."""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

from fincite.config import get_settings

MODEL_FILES = (
    "1_Pooling/config.json",
    "README.md",
    "config.json",
    "config_sentence_transformers.json",
    "model.safetensors",
    "modules.json",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
)


def main() -> int:
    settings = get_settings()
    settings.model_dir.mkdir(parents=True, exist_ok=True)
    target = settings.model_dir / Path(settings.embedding_model).name
    if (target / "config.json").is_file() and (target / "model.safetensors").is_file():
        print(f"model already exists: {target}")
        return 0
    for relative_path in MODEL_FILES:
        destination = target / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        url = (
            f"https://hf-mirror.com/{settings.embedding_model}/resolve/main/"
            f"{relative_path}"
        )
        request = urllib.request.Request(url, headers={"User-Agent": "FinCite/0.1"})
        print(f"download {relative_path}")
        with urllib.request.urlopen(request, timeout=180) as response:
            destination.write_bytes(response.read())
    print(f"downloaded model to {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
