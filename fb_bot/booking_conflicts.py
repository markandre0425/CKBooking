import json
from datetime import datetime, timedelta, timezone

import db


CONFLICT_DETECTED = "conflict_detected"
FORCEBOOK_CONFIRMED = "forcebook_confirmed"
EXPIRED = "expired"
DEFAULT_TTL_HOURS = 24


def _utc_now():
    return datetime.now(timezone.utc)


def _serialize(payload):
    return json.dumps(payload or {}, ensure_ascii=True, sort_keys=True)


def _deserialize(payload):
    if not payload:
        return {}
    return json.loads(payload)


def _created_at_from_row(row):
    created_at = row["created_at"]
    if created_at.endswith("Z"):
        created_at = created_at[:-1] + "+00:00"
    return datetime.fromisoformat(created_at)


def _payload_from_parts(original_text, parsed_booking, next_available, from_user_id):
    return {
        "original_text": original_text or "",
        "parsed_booking": parsed_booking or {},
        "next_available": next_available or {},
        "from_user_id": from_user_id,
    }


def _row_to_dict(row, ttl_minutes=DEFAULT_TTL_HOURS * 60):
    if row is None:
        return None
    payload = _deserialize(row["payload"])
    status = CONFLICT_DETECTED
    if row["resolved"]:
        status = FORCEBOOK_CONFIRMED
    elif _created_at_from_row(row) < (_utc_now() - timedelta(minutes=ttl_minutes)):
        status = EXPIRED
    return {
        "id": row["id"],
        "chat_id": row["chat_id"],
        "bot_message_id": row["bot_message_id"],
        "created_at": row["created_at"],
        "resolved": bool(row["resolved"]),
        "status": status,
        "original_text": payload.get("original_text", ""),
        "parsed_booking": payload.get("parsed_booking", {}),
        "next_available": payload.get("next_available", {}),
        "from_user_id": payload.get("from_user_id"),
    }


def create_pending_conflict(
    chat_id,
    bot_message_id,
    original_text,
    parsed_booking,
    next_available,
    from_user_id=None,
    ttl_hours=DEFAULT_TTL_HOURS,
):
    db.init_db()
    now = _utc_now()
    if ttl_hours <= 0:
        now = now - timedelta(days=2)
    payload = _payload_from_parts(original_text, parsed_booking, next_available, from_user_id)
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO pending_conflicts (chat_id, bot_message_id, payload, created_at, resolved)
        VALUES (?, ?, ?, ?, 0)
        ON CONFLICT(chat_id, bot_message_id) DO UPDATE SET
            payload = excluded.payload,
            created_at = excluded.created_at,
            resolved = 0
        """,
        (chat_id, bot_message_id, _serialize(payload), now.isoformat(),),
    )
    conn.commit()
    conn.close()
    return get_pending_conflict(chat_id, bot_message_id, include_resolved=True, ttl_minutes=ttl_hours * 60)


def get_pending_conflict(chat_id, bot_message_id, include_resolved=False, ttl_minutes=DEFAULT_TTL_HOURS * 60):
    db.init_db()
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT rowid AS id, chat_id, bot_message_id, payload, created_at, resolved
        FROM pending_conflicts
        WHERE chat_id = ? AND bot_message_id = ?
        LIMIT 1
        """,
        (chat_id, bot_message_id),
    )
    row = cursor.fetchone()
    conn.close()
    conflict = _row_to_dict(row, ttl_minutes=ttl_minutes)
    if not conflict:
        return None
    if conflict["status"] == CONFLICT_DETECTED:
        return conflict
    if include_resolved:
        return conflict
    return None


def mark_pending_conflict_resolved(chat_id, bot_message_id, status=FORCEBOOK_CONFIRMED):
    del status
    db.init_db()
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE pending_conflicts
        SET resolved = 1
        WHERE chat_id = ? AND bot_message_id = ? AND resolved = 0
        """,
        (chat_id, bot_message_id),
    )
    conn.commit()
    conn.close()
    return get_pending_conflict(chat_id, bot_message_id, include_resolved=True)


def resolve_pending_conflict(chat_id, bot_message_id, ttl_minutes=15):
    db.init_db()
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("BEGIN IMMEDIATE")
    cursor.execute(
        """
        SELECT rowid AS id, chat_id, bot_message_id, payload, created_at, resolved
        FROM pending_conflicts
        WHERE chat_id = ? AND bot_message_id = ?
        LIMIT 1
        """,
        (chat_id, bot_message_id),
    )
    row = cursor.fetchone()
    conflict = _row_to_dict(row, ttl_minutes=ttl_minutes)
    if not conflict or conflict["status"] != CONFLICT_DETECTED:
        conn.rollback()
        conn.close()
        return None
    cursor.execute(
        """
        UPDATE pending_conflicts
        SET resolved = 1
        WHERE rowid = ? AND resolved = 0
        """,
        (conflict["id"],),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        conn.close()
        return None
    conn.commit()
    conn.close()
    return conflict


def force_expire(conflict_id):
    db.init_db()
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE pending_conflicts
        SET created_at = ?
        WHERE rowid = ?
        """,
        ((_utc_now() - timedelta(days=2)).isoformat(), conflict_id),
    )
    conn.commit()
    conn.close()


def cleanup_expired_conflicts(ttl_minutes=15):
    db.init_db()
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cutoff = (_utc_now() - timedelta(minutes=ttl_minutes)).isoformat()
    cursor.execute(
        """
        DELETE FROM pending_conflicts
        WHERE resolved = 0 AND created_at < ?
        """,
        (cutoff,),
    )
    affected = cursor.rowcount
    conn.commit()
    conn.close()
    return affected


def expire_old_pending_conflicts():
    return cleanup_expired_conflicts(ttl_minutes=DEFAULT_TTL_HOURS * 60)
