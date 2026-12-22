"""SQLite persistence (stdlib sqlite3): documents, findings, agent
status, discrepancies, meaning protection, and the undo stack."""
import json
import sqlite3
import threading
from datetime import datetime, timezone

import config

_lock = threading.Lock()

AGENTS = [
    ("extraction", "Document Extraction"),
    ("language_detection", "Language Detection"),
    ("proofreading", "Proofreading Agent"),
    ("consistency", "Consistency Agent"),
    ("verification", "Verification Agent"),
    ("final_review", "Final Review"),
]


def _connect():
    path = config.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db():
    with _lock, _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS documents (
                document_id TEXT PRIMARY KEY,
                mode TEXT NOT NULL,
                language_override TEXT NOT NULL DEFAULT 'auto',
                status TEXT NOT NULL DEFAULT 'uploaded',
                error TEXT,
                ai_available INTEGER NOT NULL DEFAULT 0,
                ai_message TEXT DEFAULT '',
                processing_time_ms INTEGER,
                files_json TEXT NOT NULL DEFAULT '[]',
                discrepancies_json TEXT NOT NULL DEFAULT '[]',
                meaning_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS findings (
                document_id TEXT NOT NULL,
                error_id TEXT NOT NULL,
                user_status TEXT NOT NULL DEFAULT 'pending',
                finding_json TEXT NOT NULL,
                PRIMARY KEY (document_id, error_id)
            );
            CREATE TABLE IF NOT EXISTS agent_status (
                document_id TEXT NOT NULL,
                name TEXT NOT NULL,
                label TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                findings_count INTEGER NOT NULL DEFAULT 0,
                execution_time_ms INTEGER,
                message TEXT DEFAULT '',
                PRIMARY KEY (document_id, name)
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id TEXT NOT NULL,
                error_id TEXT,
                event TEXT NOT NULL,
                detail_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id TEXT NOT NULL,
                previous_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        columns = {row[1] for row in conn.execute(
            "PRAGMA table_info(documents)")}
        if "alignment_json" not in columns:
            conn.execute(
                "ALTER TABLE documents ADD COLUMN alignment_json "
                "TEXT NOT NULL DEFAULT '{}'")
        if "reference_index" not in columns:
            # Comparison reference chosen by the user; -1 = none.
            # Safe migration for existing databases.
            conn.execute(
                "ALTER TABLE documents ADD COLUMN reference_index "
                "INTEGER NOT NULL DEFAULT -1")


def _now():
    return datetime.now(timezone.utc).isoformat()


def create_document(document_id, mode, language_override, files,
                    reference_index=-1):
    init_db()
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO documents (document_id, mode, language_override,"
            " status, files_json, reference_index, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (document_id, mode, language_override, "uploaded",
             json.dumps(files),
             reference_index if isinstance(reference_index, int)
             else -1, _now()))
    reset_agent_status(document_id)


def get_document(document_id):
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE document_id=?",
            (document_id,)).fetchone()
    if row is None:
        return None
    doc = dict(row)
    doc["files"] = json.loads(doc.pop("files_json"))
    doc["discrepancies"] = json.loads(doc.pop("discrepancies_json"))
    doc["meaning_protection"] = json.loads(doc.pop("meaning_json"))
    doc["alignment"] = json.loads(doc.pop("alignment_json", "{}")
                                  or "{}")
    doc["ai_available"] = bool(doc["ai_available"])
    if not isinstance(doc.get("reference_index"), int):
        doc["reference_index"] = -1
    return doc


def update_document(document_id, **fields):
    if not fields:
        return
    mapping = {"files": "files_json", "discrepancies": "discrepancies_json",
               "meaning_protection": "meaning_json",
               "alignment": "alignment_json"}
    sets, values = [], []
    for key, value in fields.items():
        column = mapping.get(key, key)
        if column.endswith("_json"):
            value = json.dumps(value)
        if key == "ai_available":
            value = int(bool(value))
        sets.append(f"{column}=?")
        values.append(value)
    values.append(document_id)
    with _lock, _connect() as conn:
        conn.execute(
            f"UPDATE documents SET {', '.join(sets)} WHERE document_id=?",
            values)


def list_documents():
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM documents ORDER BY created_at DESC").fetchall()
    docs = []
    for row in rows:
        doc = dict(row)
        doc["files"] = json.loads(doc.pop("files_json"))
        doc.pop("discrepancies_json", None)
        doc.pop("meaning_json", None)
        doc.pop("alignment_json", None)
        if not isinstance(doc.get("reference_index"), int):
            doc["reference_index"] = -1
        docs.append(doc)
    return docs


def delete_document(document_id):
    with _lock, _connect() as conn:
        for table in ("findings", "agent_status", "actions",
                      "audit_log", "documents"):
            conn.execute(
                f"DELETE FROM {table} WHERE document_id=?", (document_id,))


# --- findings -----------------------------------------------------------

def save_findings(document_id, findings):
    # Audit trail: verification decision + reason per finding.
    for finding in findings:
        record_audit(document_id, finding.get("error_id"),
                     "verification", {
                         "decision": finding.get("verification_status"),
                         "reason": finding.get("verification_reason", ""),
                     })
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM findings WHERE document_id=?",
                     (document_id,))
        conn.executemany(
            "INSERT INTO findings (document_id, error_id, user_status,"
            " finding_json) VALUES (?,?,?,?)",
            [(document_id, f["error_id"], f.get("user_status", "pending"),
              json.dumps(f)) for f in findings])


def get_findings(document_id):
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT finding_json, user_status FROM findings"
            " WHERE document_id=? ORDER BY rowid", (document_id,)).fetchall()
    findings = []
    for row in rows:
        finding = json.loads(row["finding_json"])
        finding["user_status"] = row["user_status"]
        findings.append(finding)
    return findings


def set_user_status(document_id, error_ids, status):
    """Update user_status, pushing previous values onto the undo stack."""
    current = {f["error_id"]: f["user_status"]
               for f in get_findings(document_id)}
    previous = {eid: current[eid] for eid in error_ids if eid in current}
    if not previous:
        return 0
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO actions (document_id, previous_json, created_at)"
            " VALUES (?,?,?)",
            (document_id, json.dumps(previous), _now()))
        conn.executemany(
            "UPDATE findings SET user_status=? WHERE document_id=?"
            " AND error_id=?",
            [(status, document_id, eid) for eid in previous])
    return len(previous)


def undo_last_action(document_id):
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT id, previous_json FROM actions WHERE document_id=?"
            " ORDER BY id DESC LIMIT 1", (document_id,)).fetchone()
        if row is None:
            return False
        previous = json.loads(row["previous_json"])
        conn.executemany(
            "UPDATE findings SET user_status=? WHERE document_id=?"
            " AND error_id=?",
            [(status, document_id, eid) for eid, status in previous.items()])
        conn.execute("DELETE FROM actions WHERE id=?", (row["id"],))
    return True


# --- agent status -------------------------------------------------------

def reset_agent_status(document_id):
    init_db()
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM agent_status WHERE document_id=?",
                     (document_id,))
        conn.executemany(
            "INSERT INTO agent_status (document_id, name, label)"
            " VALUES (?,?,?)",
            [(document_id, name, label) for name, label in AGENTS])


def update_agent_status(document_id, name, status=None, findings_count=None,
                        execution_time_ms=None, message=None):
    if not document_id:
        return
    sets, values = [], []
    for column, value in (("status", status),
                          ("findings_count", findings_count),
                          ("execution_time_ms", execution_time_ms),
                          ("message", message)):
        if value is not None:
            sets.append(f"{column}=?")
            values.append(value)
    if not sets:
        return
    values += [document_id, name]
    with _lock, _connect() as conn:
        conn.execute(
            f"UPDATE agent_status SET {', '.join(sets)}"
            " WHERE document_id=? AND name=?", values)


def get_agent_status(document_id):
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT name, label, status, findings_count,"
            " execution_time_ms, message FROM agent_status"
            " WHERE document_id=?", (document_id,)).fetchall()
    by_name = {r["name"]: dict(r) for r in rows}
    return [by_name.get(name, {
        "name": name, "label": label, "status": "pending",
        "findings_count": 0, "execution_time_ms": None, "message": "",
    }) for name, label in AGENTS]


# --- audit + manual resolution ------------------------------------------

def record_audit(document_id, error_id, event, detail):
    init_db()
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO audit_log (document_id, error_id, event,"
            " detail_json, created_at) VALUES (?,?,?,?,?)",
            (document_id, error_id, event, json.dumps(detail), _now()))


def get_audit(document_id):
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT error_id, event, detail_json, created_at FROM"
            " audit_log WHERE document_id=? ORDER BY id",
            (document_id,)).fetchall()
    return [{"error_id": row["error_id"], "event": row["event"],
             "detail": json.loads(row["detail_json"]),
             "created_at": row["created_at"]} for row in rows]


def update_finding(document_id, finding):
    """Persist a full finding dict (e.g. manual resolution) and its
    user_status column."""
    with _lock, _connect() as conn:
        conn.execute(
            "UPDATE findings SET finding_json=?, user_status=?"
            " WHERE document_id=? AND error_id=?",
            (json.dumps(finding), finding.get("user_status", "pending"),
             document_id, finding["error_id"]))


def clear_manual_resolutions(document_id):
    findings = get_findings(document_id)
    for finding in findings:
        if finding.get("manual_resolution"):
            finding["manual_resolution"] = None
            update_finding(document_id, finding)
