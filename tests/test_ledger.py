import sqlite3

from api import ledger


def make_conn(tmp_path):
    conn = ledger.connect(str(tmp_path / "l.db"))
    ledger.init_db(conn)
    return conn


def rec(i, **over):
    r = {"case_num": "CAS-1", "filename": f"f{i}.png", "file_path": f"http://x/uploads/{i}.png",
         "officer_name": "Off. A", "badge": "OD-1", "sha256_hash": f"{i:064x}",
         "module_used": "damage", "prediction": "00-damage", "confidence": 90}
    r.update(over)
    return r


def test_chain_links_rows_and_verifies(tmp_path):
    conn = make_conn(tmp_path)
    a = ledger.append_evidence(conn, rec(1))
    b = ledger.append_evidence(conn, rec(2))
    assert a["prev_hash"] == ledger.GENESIS_HASH
    assert b["prev_hash"] == a["row_hash"]
    report = ledger.verify_chain(conn)
    assert report["valid"] and report["total"] == 2 and report["head_hash"] == b["row_hash"]


def test_int_confidence_round_trips_through_sqlite_real(tmp_path):
    conn = make_conn(tmp_path)
    ledger.append_evidence(conn, rec(1, confidence=90, gps_lat=20, gps_lng=85))
    row = conn.execute("SELECT * FROM evidence_ledger").fetchone()
    assert row["confidence"] == 90.0
    assert ledger.record_is_intact(row)


def test_editing_a_sealed_field_is_detected(tmp_path):
    conn = make_conn(tmp_path)
    for i in range(3):
        ledger.append_evidence(conn, rec(i))
    conn.execute("UPDATE evidence_ledger SET sha256_hash = ? WHERE id = 2", ("f" * 64,))
    report = ledger.verify_chain(conn)
    assert not report["valid"]
    assert report["first_broken_id"] == 2
    assert report["issues"][0]["problem"] == "ALTERED_RECORD"


def test_deleting_a_middle_row_is_detected(tmp_path):
    conn = make_conn(tmp_path)
    for i in range(3):
        ledger.append_evidence(conn, rec(i))
    conn.execute("DELETE FROM evidence_ledger WHERE id = 2")
    report = ledger.verify_chain(conn)
    assert not report["valid"]
    assert report["issues"][0] == {**report["issues"][0], "evidence_id": 3, "problem": "BROKEN_LINK"}


def test_integrity_column_is_not_sealed(tmp_path):
    conn = make_conn(tmp_path)
    ledger.append_evidence(conn, rec(1))
    conn.execute("UPDATE evidence_ledger SET integrity = 'verified'")
    assert ledger.verify_chain(conn)["valid"]


def test_legacy_database_is_migrated_and_sealed(tmp_path):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.execute("""CREATE TABLE evidence_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, case_num TEXT,
        filename TEXT, file_path TEXT, officer_name TEXT, timestamp TEXT, sha256_hash TEXT,
        module_used TEXT, prediction TEXT, confidence REAL, integrity TEXT DEFAULT 'unverified')""")
    old.execute("INSERT INTO evidence_ledger (case_num, sha256_hash, confidence) VALUES ('CAS-OLD', ?, 88.5)", ("a" * 64,))
    old.commit(); old.close()

    conn = ledger.connect(path)
    assert ledger.init_db(conn) == 1
    assert ledger.init_db(conn) == 0          # idempotent
    new = ledger.append_evidence(conn, rec(5))
    report = ledger.verify_chain(conn)
    assert report["valid"] and report["total"] == 2 and report["head_hash"] == new["row_hash"]
