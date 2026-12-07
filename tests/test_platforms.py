import pytest

from fincite.generation.platforms import (
    EndpointValidationError,
    validate_model_base_url,
)


def test_public_https_endpoint_is_allowed() -> None:
    assert (
        validate_model_base_url("https://8.8.8.8/v1", allow_private=False)
        == "https://8.8.8.8/v1"
    )


def test_private_endpoint_requires_explicit_permission() -> None:
    with pytest.raises(EndpointValidationError):
        validate_model_base_url("http://127.0.0.1:11434/v1", allow_private=False)
    assert (
        validate_model_base_url("http://127.0.0.1:11434/v1", allow_private=True)
        == "http://127.0.0.1:11434/v1"
    )


def test_endpoint_credentials_are_rejected() -> None:
    with pytest.raises(EndpointValidationError):
        validate_model_base_url(
            "https://user:pass@example.com/v1",
            allow_private=False,
        )
