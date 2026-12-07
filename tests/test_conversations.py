from decimal import Decimal

from fastapi.testclient import TestClient

from fincite.api.app import _contextual_question, app


class FakeConversationStore:
    def __init__(self) -> None:
        self.messages: list[dict] = []
        self.title = "新对话"

    def create(self, session_id: str, title: str = "新对话"):
        return self.get("conversation-1", session_id=session_id)

    def list(self, session_id: str, limit: int = 30):
        return [
            {
                "id": "conversation-1",
                "title": self.title,
                "created_at": "2026-12-07T00:00:00",
                "updated_at": "2026-12-07T00:00:01",
            }
        ]

    def get(self, conversation_id: str, session_id: str):
        return {
            "id": "conversation-1",
            "title": self.title,
            "created_at": "2026-12-07T00:00:00",
            "updated_at": "2026-12-07T00:00:01",
            "messages": list(self.messages),
        }

    def recent_messages(self, conversation_id: str, session_id: str, limit: int = 8):
        return self.messages[-limit:]

    def append_exchange(self, conversation_id: str, session_id: str, question: str, result: dict):
        self.messages.extend(
            [
                {
                    "id": f"u-{len(self.messages)}",
                    "role": "user",
                    "content": question,
                    "status": "ok",
                    "request_id": result["request_id"],
                    "metadata": {},
                    "created_at": "2026-12-07T00:00:00",
                },
                {
                    "id": f"a-{len(self.messages)}",
                    "role": "assistant",
                    "content": result["answer"],
                    "status": result["status"],
                    "request_id": result["request_id"],
                    "metadata": result,
                    "created_at": "2026-12-07T00:00:01",
                },
            ]
        )
        self.title = question[:80]

    def delete(self, conversation_id: str, session_id: str):
        return None


def _metric_row(metric_key: str, display: str, value: str, chunk: str) -> dict:
    return {
        "metric_key": metric_key,
        "report_year": 2025,
        "value_decimal": Decimal(value),
        "unit": "CNY",
        "display_value": display,
        "raw_value": "1",
        "raw_unit": "千元",
        "document_id": "000333-2025-annual",
        "pdf_page": 9,
        "chunk_id": chunk,
        "row_label": metric_key,
        "column_label": "2025",
        "chunk_text": f"{metric_key} 1",
        "reported_page": "8",
        "section": "主要会计数据和财务指标",
        "bbox": [0, 0, 595, 842],
    }


def test_contextual_question_inherits_previous_year() -> None:
    history = [
        {"role": "user", "content": "2025年营业收入是多少"},
        {"role": "assistant", "content": "4564.52亿元"},
    ]
    assert _contextual_question("那净利润呢？", history) == (
        "上一问：2025年营业收入是多少\n当前追问：那净利润呢？"
    )
    assert _contextual_question("2024年净利润呢？", history) == "2024年净利润呢？"


def test_contextual_question_finds_year_across_multiple_followups() -> None:
    history = [
        {"role": "user", "content": "2025年营业收入是多少"},
        {"role": "assistant", "content": "4564.52亿元"},
        {"role": "user", "content": "那净利润呢？"},
        {"role": "assistant", "content": "439.45亿元"},
    ]
    contextual = _contextual_question("那经营现金流呢？", history)
    assert "上下文：2025年营业收入是多少" in contextual
    assert "上一问：那净利润呢？" in contextual


def test_conversation_memory_links_followup_to_previous_year() -> None:
    store = FakeConversationStore()
    app.state.conversation_store = store
    app.state.metric_rows = [
        _metric_row("revenue", "4564.52亿元", "456451731000", "revenue-2025"),
        _metric_row(
            "net_profit_parent",
            "439.45亿元",
            "43945411000",
            "profit-2025",
        ),
    ]
    client = TestClient(app)
    try:
        created = client.post("/api/v1/conversations", json={"title": "测试会话"})
        assert created.status_code == 201
        conversation_id = created.json()["id"]

        first = client.post(
            "/api/v1/ask",
            json={
                "question": "2025年营业收入是多少",
                "conversation_id": conversation_id,
            },
        )
        assert first.status_code == 200

        second = client.post(
            "/api/v1/ask",
            json={"question": "那净利润呢？", "conversation_id": conversation_id},
        )
        assert second.status_code == 200
        assert "439.45亿元" in second.json()["answer"]
        assert [message["content"] for message in store.messages if message["role"] == "user"] == [
            "2025年营业收入是多少",
            "那净利润呢？",
        ]
    finally:
        app.state.conversation_store = None
        app.state.metric_rows = None
