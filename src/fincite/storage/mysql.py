"""MySQL persistence for reports, pages, chunks, metrics, and index runs."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pymysql
from pymysql.constants import CLIENT
from pymysql.cursors import DictCursor

from fincite.config import Settings
from fincite.ingestion.manifest import ReportManifest, ReportSource


class DatabaseError(RuntimeError):
    """Raised for actionable MySQL persistence failures."""


class MySQLDatabase:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def connect(self, *, autocommit: bool = False) -> pymysql.Connection:
        try:
            return pymysql.connect(
                host=self.settings.mysql_host,
                port=self.settings.mysql_port,
                user=self.settings.mysql_user,
                password=self.settings.mysql_password,
                database=self.settings.mysql_database,
                charset="utf8mb4",
                cursorclass=DictCursor,
                autocommit=autocommit,
            )
        except pymysql.MySQLError as exc:
            raise DatabaseError(f"cannot connect to MySQL database: {exc}") from exc

    def initialize(self, schema_path: Path) -> None:
        sql = schema_path.read_text(encoding="utf-8")
        try:
            connection = pymysql.connect(
                host=self.settings.mysql_host,
                port=self.settings.mysql_port,
                user=self.settings.mysql_user,
                password=self.settings.mysql_password,
                database=self.settings.mysql_database,
                charset="utf8mb4",
                cursorclass=DictCursor,
                autocommit=True,
                client_flag=CLIENT.MULTI_STATEMENTS,
            )
            with connection.cursor() as cursor:
                cursor.execute(sql)
            connection.close()
        except pymysql.MySQLError as exc:
            raise DatabaseError(f"failed to initialize MySQL schema: {exc}") from exc

    @contextmanager
    def transaction(self) -> Iterator[pymysql.cursors.DictCursor]:
        connection = self.connect()
        try:
            with connection.cursor() as cursor:
                yield cursor
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


class ReportRepository:
    def __init__(self, database: MySQLDatabase) -> None:
        self.database = database

    def upsert_company(self, manifest: ReportManifest) -> None:
        with self.database.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO companies(code, name, exchange)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  name=VALUES(name), exchange=VALUES(exchange)
                """,
                (manifest.company_code, manifest.company_name, manifest.exchange),
            )

    def replace_report(
        self,
        *,
        source: ReportSource,
        document_id: str,
        sha256: str,
        page_count: int,
        pages: list[dict[str, Any]],
        chunks: list[dict[str, Any]],
        quality: dict[str, Any],
    ) -> None:
        with self.database.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO reports(
                  document_id, company_code, report_year, report_type, title,
                  source_name, source_url, disclosure_id, retrieved_at,
                  file_name, sha256, page_count, is_full_report, source_note,
                  quality_status
                ) VALUES (
                  %s, %s, %s, 'annual', %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s, %s
                )
                ON DUPLICATE KEY UPDATE
                  title=VALUES(title),
                  source_name=VALUES(source_name),
                  source_url=VALUES(source_url),
                  disclosure_id=VALUES(disclosure_id),
                  retrieved_at=VALUES(retrieved_at),
                  file_name=VALUES(file_name),
                  sha256=VALUES(sha256),
                  page_count=VALUES(page_count),
                  is_full_report=VALUES(is_full_report),
                  source_note=VALUES(source_note),
                  quality_status=VALUES(quality_status)
                """,
                (
                    document_id,
                    "000333",
                    source.report_year,
                    source.title,
                    source.source_name,
                    source.source_url,
                    source.disclosure_id,
                    _mysql_datetime(source.retrieved_at),
                    source.file_name,
                    sha256,
                    page_count,
                    source.is_full_report,
                    source.source_note,
                    quality.get("status", "unchecked"),
                ),
            )
            cursor.execute("DELETE FROM pages WHERE document_id=%s", (document_id,))
            cursor.executemany(
                """
                INSERT INTO pages(
                  document_id, pdf_page, reported_page, page_mapping_confidence,
                  section, text, text_chars, is_blank, likely_scanned,
                  width, height, source_hash
                ) VALUES (
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                [
                    (
                        page["document_id"],
                        page["pdf_page"],
                        page["reported_page"],
                        page["page_mapping_confidence"],
                        page["section"],
                        page["text"],
                        page["text_chars"],
                        page["is_blank"],
                        page["likely_scanned"],
                        page["width"],
                        page["height"],
                        page["source_hash"],
                    )
                    for page in pages
                ],
            )
            cursor.executemany(
                """
                INSERT INTO chunks(
                  chunk_id, document_id, company_code, report_year, pdf_page,
                  reported_page, section, chunk_type, text, char_start,
                  char_end, bbox, token_count, chunk_hash
                ) VALUES (
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                [
                    (
                        chunk["chunk_id"],
                        chunk["document_id"],
                        chunk["company_code"],
                        chunk["year"],
                        chunk["pdf_page"],
                        chunk["reported_page"],
                        chunk["section"],
                        chunk["chunk_type"],
                        chunk["text"],
                        chunk["char_start"],
                        chunk["char_end"],
                        json.dumps(chunk["bbox"]) if chunk.get("bbox") else None,
                        None,
                        chunk["chunk_hash"],
                    )
                    for chunk in chunks
                ],
            )

    def load_chunks(self, *, years: set[int] | None = None) -> list[dict[str, Any]]:
        where = ""
        params: tuple[Any, ...] = ()
        if years:
            placeholders = ",".join(["%s"] * len(years))
            where = f"WHERE report_year IN ({placeholders})"
            params = tuple(sorted(years))
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT chunk_id, document_id, company_code, report_year AS year,
                           pdf_page, reported_page, section, chunk_type, text,
                           char_start, char_end, bbox, token_count, chunk_hash
                    FROM chunks
                    {where}
                    ORDER BY report_year, pdf_page, chunk_id
                    """,
                    params,
                )
                rows = cursor.fetchall()
        finally:
            connection.close()
        for row in rows:
            row["bbox"] = _normalize_bbox(row["bbox"])
        return rows

    def load_pages(self) -> list[dict[str, Any]]:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT p.document_id, r.report_year, p.pdf_page, p.reported_page,
                           p.section, p.text
                    FROM pages p
                    JOIN reports r USING(document_id)
                    ORDER BY r.report_year, p.pdf_page
                    """
                )
                return cursor.fetchall()
        finally:
            connection.close()

    def load_metrics(
        self,
        *,
        metric_key: str,
        years: set[int] | None = None,
    ) -> list[dict[str, Any]]:
        where = "WHERE m.metric_key=%s"
        params: list[Any] = [metric_key]
        if years:
            placeholders = ",".join(["%s"] * len(years))
            where += f" AND m.report_year IN ({placeholders})"
            params.extend(sorted(years))
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT m.metric_key, m.report_year, m.value_decimal, m.unit,
                           m.display_value, m.raw_value, m.raw_unit,
                           m.document_id, m.pdf_page, m.chunk_id, m.row_label,
                           m.column_label, c.text AS chunk_text,
                           c.reported_page, c.section, c.bbox
                    FROM metrics m
                    JOIN chunks c ON c.chunk_id = m.chunk_id
                    {where}
                    ORDER BY m.report_year
                    """,
                    params,
                )
                rows = cursor.fetchall()
        finally:
            connection.close()
        for row in rows:
            row["bbox"] = _normalize_bbox(row["bbox"])
        return rows

    def load_all_metrics(self) -> list[dict[str, Any]]:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT m.metric_key, m.report_year, m.value_decimal, m.unit,
                           m.display_value, m.raw_value, m.raw_unit,
                           m.document_id, m.pdf_page, m.chunk_id, m.row_label,
                           m.column_label, c.text AS chunk_text,
                           c.reported_page, c.section, c.bbox
                    FROM metrics m
                    JOIN chunks c ON c.chunk_id = m.chunk_id
                    ORDER BY m.metric_key, m.report_year
                    """
                )
                rows = cursor.fetchall()
        finally:
            connection.close()
        for row in rows:
            row["bbox"] = _normalize_bbox(row["bbox"])
        return rows

    def record_index_manifest(self, manifest: dict[str, Any]) -> None:
        with self.database.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO index_runs(
                  index_version, engine, dense, years_json, chunk_count,
                  page_count, malformed_chunks, manifest_json
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    manifest["index_version"],
                    manifest["engine"],
                    manifest["dense"],
                    json.dumps(manifest["years"]),
                    manifest["chunks"],
                    manifest["pages"],
                    manifest.get("malformed_chunks", 0),
                    json.dumps(manifest, ensure_ascii=False),
                ),
            )

    def replace_metrics(self, rows: list[dict[str, Any]]) -> None:
        with self.database.transaction() as cursor:
            cursor.execute("DELETE FROM metrics")
            cursor.executemany(
                """
                INSERT INTO metrics(
                  metric_key, report_year, value_decimal, unit, display_value,
                  raw_value, raw_unit, document_id, pdf_page, chunk_id,
                  row_label, column_label, extraction_method, confidence
                ) VALUES (
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                [
                    (
                        row["metric_key"],
                        row["report_year"],
                        row["value_decimal"],
                        row["unit"],
                        row["display_value"],
                        row["raw_value"],
                        row["raw_unit"],
                        row["document_id"],
                        row["pdf_page"],
                        row["chunk_id"],
                        row["row_label"],
                        row["column_label"],
                        row["extraction_method"],
                        row["confidence"],
                    )
                    for row in rows
                ],
            )

    def replace_embeddings(
        self,
        *,
        model_name: str,
        chunks: list[dict[str, Any]],
        vectors: np.ndarray,
    ) -> None:
        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape[0] != len(chunks):
            raise DatabaseError("embedding matrix shape does not match chunks")
        dimension = int(matrix.shape[1])
        with self.database.transaction() as cursor:
            cursor.execute(
                "DELETE FROM chunk_embeddings WHERE model_name=%s",
                (model_name,),
            )
            cursor.executemany(
                """
                INSERT INTO chunk_embeddings(
                  chunk_id, model_name, dimension, vector_blob
                ) VALUES (%s, %s, %s, %s)
                """,
                [
                    (
                        chunk["chunk_id"],
                        model_name,
                        dimension,
                        matrix[index].tobytes(),
                    )
                    for index, chunk in enumerate(chunks)
                ],
            )

    def load_embeddings(
        self,
        *,
        model_name: str,
    ) -> tuple[list[str], np.ndarray] | None:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT chunk_id, dimension, vector_blob
                    FROM chunk_embeddings
                    WHERE model_name=%s
                    ORDER BY chunk_id
                    """,
                    (model_name,),
                )
                rows = cursor.fetchall()
        finally:
            connection.close()
        if not rows:
            return None
        dimensions = {int(row["dimension"]) for row in rows}
        if len(dimensions) != 1:
            raise DatabaseError("embedding rows contain inconsistent dimensions")
        dimension = dimensions.pop()
        chunk_ids = [str(row["chunk_id"]) for row in rows]
        matrix = np.vstack(
            [
                np.frombuffer(row["vector_blob"], dtype=np.float32, count=dimension)
                for row in rows
            ]
        )
        return chunk_ids, matrix

    def latest_index_manifest(self) -> dict[str, Any]:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT manifest_json FROM index_runs ORDER BY id DESC LIMIT 1"
                )
                row = cursor.fetchone()
        finally:
            connection.close()
        if not row:
            return {}
        value = row["manifest_json"]
        return json.loads(value) if isinstance(value, str) else value

    def get_report(self, document_id: str) -> dict[str, Any] | None:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT document_id, company_code, report_year, title,
                           file_name, sha256, page_count, quality_status
                    FROM reports
                    WHERE document_id=%s
                    """,
                    (document_id,),
                )
                return cursor.fetchone()
        finally:
            connection.close()

    def list_reports(self) -> list[dict[str, Any]]:
        connection = self.database.connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT document_id, company_code, report_year, title,
                           file_name, sha256, page_count, quality_status
                    FROM reports
                    ORDER BY report_year
                    """
                )
                return cursor.fetchall()
        finally:
            connection.close()


def _mysql_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=None)


def _normalize_bbox(value: Any) -> list[float] | None:
    while isinstance(value, str):
        value = json.loads(value)
    if value is None:
        return None
    if isinstance(value, dict):
        return [
            float(value["x0"]),
            float(value["y0"]),
            float(value["x1"]),
            float(value["y1"]),
        ]
    if isinstance(value, (list, tuple)) and len(value) == 4:
        return [float(item) for item in value]
    raise DatabaseError(f"invalid bbox stored in MySQL: {value!r}")
