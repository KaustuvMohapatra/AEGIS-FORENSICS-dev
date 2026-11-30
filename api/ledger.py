"""Tamper-evident evidence ledger (SQLite + SHA-256 hash chain).

Every row in ``evidence_ledger`` stores:

* ``prev_hash`` – the ``row_hash`` of the row before it (``GENESIS_HASH`` for the first row)
* ``row_hash``  – SHA-256 over ``prev_hash`` plus the row's sealed fields (``SEALED_FIELDS``)

Editing a sealed field, deleting a row, or re-ordering rows therefore breaks the
chain, and :func:`verify_chain` reports where. The mutable ``integrity`` column
(the result of the latest file re-hash) is deliberately *not* sealed; every
re-hash is recorded as its own row in ``integrity_checks`` instead.

Deleting rows from the *end* of the chain cannot be detected from the database
alone. Publish or store the ``head_hash`` returned by :func:`verify_chain`
somewhere outside the server (a case file, an email, a public timestamping
service) to anchor it.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Iterable

GENESIS_HASH = "0" * 64

# Fields covered by row_hash. Order is irrelevant (canonical JSON sorts keys),
# but the *set* is part of the format: changing it invalidates existing chains.
SEALED_FIELDS: tuple[str, ...] = (
    "case_num", "filename", "file_path", "officer_name", "badge", "timestamp",
    "sha256_hash", "client_hash", "module_used", "prediction", "confidence",
    "gps_lat", "gps_lng",
)

_EVIDENCE_COLUMNS = {
    # column name: SQL type (used to migrate older databases)
    "case_num": "TEXT", "filename": "TEXT", "file_path": "TEXT", "officer_name": "TEXT",
    "timestamp": "TEXT", "sha256_hash": "TEXT", "module_used": "TEXT", "prediction": "TEXT",
    "confidence": "REAL", "integrity": "TEXT DEFAULT 'unverified'",
    "badge": "TEXT", "client_hash": "TEXT", "gps_lat": "REAL", "gps_lng": "REAL",
    "prev_hash": "TEXT", "row_hash": "TEXT",
}


def utc_now() -> str:
    """ISO-8601 timestamp in UTC with an explicit offset."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path: str) -> sqlite3.Connection:
    # isolation_level=None → autocommit; we open explicit transactions where needed.
    conn = sqlite3.connect(db_path, isolation_level=None, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def init_db(conn: sqlite3.Connection) -> int:
    """Create/migrate tables and seal any legacy rows. Returns rows newly sealed."""
    conn.execute("""CREATE TABLE IF NOT EXISTS evidence_ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT, case_num TEXT, filename TEXT,
        file_path TEXT, officer_name TEXT, timestamp TEXT, sha256_hash TEXT,
        module_used TEXT, prediction TEXT, confidence REAL, integrity TEXT DEFAULT 'unverified'
    )""")
    existing = _columns(conn, "evidence_ledger")
    for name, sql_type in _EVIDENCE_COLUMNS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE evidence_ledger ADD COLUMN {name} {sql_type}")

    conn.execute("""CREATE TABLE IF NOT EXISTS suspect_verifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, case_num TEXT, officer_name TEXT,
        timestamp TEXT, probe_filename TEXT, probe_file_path TEXT, probe_hash TEXT,
        matched_suspect TEXT, distance REAL, confidence REAL, verdict TEXT, threshold_used REAL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS integrity_checks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, evidence_id INTEGER, case_num TEXT,
        officer_name TEXT, timestamp TEXT, original_hash TEXT, recomputed_hash TEXT,
        file_path TEXT, result TEXT, flagged INTEGER DEFAULT 0
    )""")
    return seal_unsealed_rows(conn)


_REAL_FIELDS = ("confidence", "gps_lat", "gps_lng")


def compute_row_hash(prev_hash: str, record: dict[str, Any]) -> str:
    payload = {field: record.get(field) for field in SEALED_FIELDS}
    # SQLite REAL columns hand back 90 as 90.0; normalise so the JSON is identical
    # whether we hash the value we are about to insert or the value read back.
    for field in _REAL_FIELDS:
        if payload[field] is not None:
            payload[field] = float(payload[field])
    payload["prev_hash"] = prev_hash
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _head_hash(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT row_hash FROM evidence_ledger WHERE row_hash IS NOT NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return row["row_hash"] if row else GENESIS_HASH


def append_evidence(conn: sqlite3.Connection, record: dict[str, Any], integrity: str = "unverified") -> dict[str, Any]:
    """Append one sealed row. Serialised with BEGIN IMMEDIATE so concurrent
    requests can never link two rows to the same predecessor."""
    record = {field: record.get(field) for field in SEALED_FIELDS}
    record["timestamp"] = record["timestamp"] or utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        prev_hash = _head_hash(conn)
        row_hash = compute_row_hash(prev_hash, record)
        cols = list(SEALED_FIELDS) + ["integrity", "prev_hash", "row_hash"]
        values = [record[f] for f in SEALED_FIELDS] + [integrity, prev_hash, row_hash]
        cur = conn.execute(
            f"INSERT INTO evidence_ledger ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            values,
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return {"id": cur.lastrowid, "prev_hash": prev_hash, "row_hash": row_hash, "timestamp": record["timestamp"]}


def seal_unsealed_rows(conn: sqlite3.Connection) -> int:
    """Chain rows written before hash-chaining existed (row_hash IS NULL).

    Legacy rows are sealed with their *current* contents: the chain proves
    nothing about what happened to them before this migration ran.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        sealed = 0
        prev = GENESIS_HASH
        for row in conn.execute("SELECT * FROM evidence_ledger ORDER BY id ASC").fetchall():
            if row["row_hash"] is None:
                row_hash = compute_row_hash(prev, dict(row))
                conn.execute("UPDATE evidence_ledger SET prev_hash = ?, row_hash = ? WHERE id = ?",
                             (prev, row_hash, row["id"]))
                prev = row_hash
                sealed += 1
            else:
                prev = row["row_hash"]
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return sealed


def record_is_intact(row: sqlite3.Row | dict[str, Any]) -> bool:
    """True if a single row's sealed fields still match its own row_hash."""
    row = dict(row)
    if not row.get("row_hash") or not row.get("prev_hash"):
        return False
    return compute_row_hash(row["prev_hash"], row) == row["row_hash"]


def verify_chain(conn: sqlite3.Connection, rows: Iterable[sqlite3.Row] | None = None, max_issues: int = 50) -> dict[str, Any]:
    """Walk the whole chain and report every broken link or altered row."""
    if rows is None:
        rows = conn.execute("SELECT * FROM evidence_ledger ORDER BY id ASC").fetchall()
    issues: list[dict[str, Any]] = []
    expected_prev = GENESIS_HASH
    total = 0
    for row in rows:
        total += 1
        row = dict(row)
        if row.get("prev_hash") != expected_prev:
            issues.append({"evidence_id": row["id"], "problem": "BROKEN_LINK",
                           "detail": "prev_hash does not match the previous row: a row was deleted, inserted or reordered."})
        if not row.get("row_hash") or compute_row_hash(row.get("prev_hash") or "", row) != row["row_hash"]:
            issues.append({"evidence_id": row["id"], "problem": "ALTERED_RECORD",
                           "detail": "Sealed fields no longer match row_hash: the record was edited after sealing."})
        expected_prev = row.get("row_hash") or ""
        if len(issues) >= max_issues:
            break
    return {
        "valid": not issues,
        "total": total,
        "head_hash": expected_prev if total else GENESIS_HASH,
        "first_broken_id": issues[0]["evidence_id"] if issues else None,
        "issues": issues,
        "checked_at": utc_now(),
    }
