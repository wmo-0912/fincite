"""MySQL-backed conversation history and evidence citation persistence."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fincite.storage.mysql import DatabaseError, MySQLDatabase


class ConversationNotFound(DatabaseError):
    """Raised when a conversation is absent or belongs to another session."""


class ConversationStore:
    def __init__(self, database: MySQLDatabase) -> None:
        self.database = database

    def create(self, session_id: str, title: str = "新对话") -> dict[str, Any]:
        conversation_id = str(uuid.uuid4())
        with self.database.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO conversations(id, session_id, title)
                VALUES (%s, %s, %s)
                """,
                (conversation_id, session_id, title[:255] or "新对话"),
            )
        return self.get(conversation_id, session_id=session_id)

    def list(self, session_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, title, created_at, updated_at
                    FROM conversations
                    WHERE session_id=%s AND deleted_at IS NULL
                    ORDER BY updated_at DESC
                    LIMIT %s
                    """,
                    (session_id, limit),
                )
                return cursor.fetchall()
        finally:
            connection.close()

    def get(self, conversation_id: str, *, session_id: str) -> dict[str, Any]:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, title, created_at, updated_at
                    FROM conversations
                    WHERE id=%s AND session_id=%s AND deleted_at IS NULL
                    """,
                    (conversation_id, session_id),
                )
                conversation = cursor.fetchone()
                if not conversation:
                    raise ConversationNotFound("conversation not found")
                cursor.execute(
                    """
                    SELECT id, role, content, status, request_id, metadata_json, created_at
                    FROM messages
                    WHERE conversation_id=%s
                    ORDER BY created_at, id
                    """,
                    (conversation_id,),
                )
                messages = cursor.fetchall()
        finally:
            connection.close()
        for message in messages:
            metadata = message.pop("metadata_json", "{}")
            message["metadata"] = (
                json.loads(metadata) if isinstance(metadata, str) else metadata
            )
        conversation["messages"] = messages
        return conversation

    def recent_messages(
        self,
        conversation_id: str,
        *,
        session_id: str,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        detail = self.get(conversation_id, session_id=session_id)
        return detail["messages"][-limit:]

    def append_exchange(
        self,
        conversation_id: str,
        *,
        session_id: str,
        question: str,
        result: dict[str, Any],
    ) -> None:
        self.get(conversation_id, session_id=session_id)
        user_message_id = str(uuid.uuid4())
        assistant_message_id = str(uuid.uuid4())
        source_by_evidence = {
            source["evidence_id"]: source["chunk_id"]
            for source in result.get("sources", [])
        }
        with self.database.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO messages(
                  id, conversation_id, role, content, status, request_id, metadata_json
                ) VALUES (%s, %s, 'user', %s, 'ok', %s, %s)
                """,
                (
                    user_message_id,
                    conversation_id,
                    question,
                    result.get("request_id"),
                    json.dumps({}, ensure_ascii=False),
                ),
            )
            cursor.execute(
                """
                INSERT INTO messages(
                  id, conversation_id, role, content, status, request_id, metadata_json
                ) VALUES (%s, %s, 'assistant', %s, %s, %s, %s)
                """,
                (
                    assistant_message_id,
                    conversation_id,
                    result["answer"],
                    result["status"],
                    result.get("request_id"),
                    json.dumps(result, ensure_ascii=False),
                ),
            )
            for claim in result.get("claims", []):
                claim_db_id = str(uuid.uuid4())
                cursor.execute(
                    """
                    INSERT INTO claims(
                      id, message_id, claim_type, text, verified, verification_json
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        claim_db_id,
                        assistant_message_id,
                        claim["claim_type"],
                        claim["text"],
                        claim["verified"],
                        json.dumps(
                            {
                                "claim_id": claim["claim_id"],
                                "evidence_ids": claim["evidence_ids"],
                            },
                            ensure_ascii=False,
                        ),
                    ),
                )
                for evidence_id in claim.get("evidence_ids", []):
                    chunk_id = source_by_evidence.get(evidence_id)
                    if not chunk_id:
                        continue
                    cursor.execute(
                        """
                        INSERT IGNORE INTO claim_citations(
                          claim_id, chunk_id, evidence_id_in_request
                        ) VALUES (%s, %s, %s)
                        """,
                        (claim_db_id, chunk_id, evidence_id),
                    )
            cursor.execute(
                """
                UPDATE conversations
                SET updated_at=CURRENT_TIMESTAMP(6),
                    title=IF(title='新对话', %s, title)
                WHERE id=%s
                """,
                (question[:80], conversation_id),
            )

    def delete(self, conversation_id: str, *, session_id: str) -> None:
        with self.database.transaction() as cursor:
            cursor.execute(
                """
                UPDATE conversations
                SET deleted_at=CURRENT_TIMESTAMP(6)
                WHERE id=%s AND session_id=%s AND deleted_at IS NULL
                """,
                (conversation_id, session_id),
            )
            if cursor.rowcount == 0:
                raise ConversationNotFound("conversation not found")
