from fincite.security.secrets import SecretCipher


def test_api_key_encryption_roundtrip_and_fingerprint() -> None:
    cipher = SecretCipher("a-long-local-test-master-secret")
    encrypted = cipher.encrypt("sk-test-secret")
    assert encrypted.ciphertext != b"sk-test-secret"
    assert len(encrypted.fingerprint) == 16
    assert "sk-test-secret" not in encrypted.fingerprint
    assert cipher.decrypt(encrypted.ciphertext, encrypted.nonce) == "sk-test-secret"
