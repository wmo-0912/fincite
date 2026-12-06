from dataclasses import replace
from pathlib import Path

import pytest

from fincite.config import get_settings


@pytest.fixture
def settings_factory():
    base = get_settings()

    def factory(**changes):
        return replace(base, **changes)

    return factory


@pytest.fixture
def project_root() -> Path:
    return Path(__file__).resolve().parents[1]
