"""Persist encrypted, session-scoped model credentials in MySQL."""

from __future__ import annotations

from dataclasses import dataclass

from fincite.storage.mysql import MySQLDatabase


@dataclass(frozen=True, slots=True)
class ModelSettingRecord:
    owner_key: str
    provider: str
    base_url: str
    primary_model: str
    fallback_model: str
    encrypted_api_key: bytes
    key_nonce: bytes
    key_fingerprint: str


class ModelSettingsStore:
    def __init__(self, database: MySQLDatabase) -> None:
        self.database = database

    def get(self, owner_key: str) -> ModelSettingRecord | None:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT owner_key, provider, base_url, primary_model,
                           fallback_model, encrypted_api_key, key_nonce,
                           key_fingerprint
                    FROM model_settings
                    WHERE owner_key=%s
                    """,
                    (owner_key,),
                )
                row = cursor.fetchone()
        finally:
            connection.close()
        if not row:
            return None
        row["encrypted_api_key"] = bytes(row["encrypted_api_key"])
        row["key_nonce"] = bytes(row["key_nonce"])
        return ModelSettingRecord(**row)

    def upsert(self, record: ModelSettingRecord) -> None:
        with self.database.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO model_settings(
                  owner_key, provider, base_url, primary_model, fallback_model,
                  encrypted_api_key, key_nonce, key_fingerprint
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  provider=VALUES(provider),
                  base_url=VALUES(base_url),
                  primary_model=VALUES(primary_model),
                  fallback_model=VALUES(fallback_model),
                  encrypted_api_key=VALUES(encrypted_api_key),
                  key_nonce=VALUES(key_nonce),
                  key_fingerprint=VALUES(key_fingerprint)
                """,
                (
                    record.owner_key,
                    record.provider,
                    record.base_url,
                    record.primary_model,
                    record.fallback_model,
                    record.encrypted_api_key,
                    record.key_nonce,
                    record.key_fingerprint,
                ),
            )

    def delete(self, owner_key: str) -> None:
        with self.database.transaction() as cursor:
            cursor.execute(
                "DELETE FROM model_settings WHERE owner_key=%s",
                (owner_key,),
            )
