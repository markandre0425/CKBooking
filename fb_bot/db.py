import sqlite3
import os
from datetime import datetime
from db_paths import get_db_path

DB_PATH = get_db_path()

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Sets up all tables for CKBooking automation."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. posts table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL,
            content TEXT NOT NULL,
            media_path TEXT,
            scheduled_for TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
        )
    ''')
    
    # 2. analytics table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS analytics (
            post_id INTEGER PRIMARY KEY,
            likes INTEGER DEFAULT 0,
            comments INTEGER DEFAULT 0,
            shares INTEGER DEFAULT 0,
            reach INTEGER DEFAULT 0,
            last_updated TEXT,
            FOREIGN KEY (post_id) REFERENCES posts (id)
        )
    ''')
    
    # 3. context table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS context (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_date TEXT NOT NULL,
            event_name TEXT NOT NULL,
            target_audience TEXT
        )
    ''')

    # 4. news_events table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS news_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            headline TEXT UNIQUE,
            canva_design_id TEXT,
            sentiment_score REAL,
            status TEXT DEFAULT 'pending',
            created_at TEXT
        )
    ''')
    
    # 5. news_cache table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS news_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cache_date TEXT NOT NULL,
            news_text TEXT NOT NULL,
            fetch_count INTEGER DEFAULT 1,
            created_at TEXT
        )
    ''')
    
    # 6. successful_interactions table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS successful_interactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guest_query TEXT NOT NULL,
            human_response TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')

    # 7. guest_greetings table — Smart Greeting memory
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS guest_greetings (
            sender_id TEXT PRIMARY KEY,
            last_greeted_at TEXT NOT NULL
        )
    ''')

    # 8. pending booking conflicts for Telegram /forcebook flow
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pending_booking_conflicts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            bot_message_id INTEGER NOT NULL,
            from_user_id INTEGER,
            original_text TEXT NOT NULL,
            parsed_booking_json TEXT NOT NULL,
            next_available_json TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            resolved_at TEXT
        )
    ''')
    cursor.execute('''
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pending_booking_conflicts_active
        ON pending_booking_conflicts(chat_id, bot_message_id)
        WHERE status = 'conflict_detected'
    ''')

    # 9. canonical pending conflict model for redesigned forcebook flow
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pending_conflicts (
            chat_id INTEGER NOT NULL,
            bot_message_id INTEGER NOT NULL,
            payload TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            resolved BOOLEAN DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pending_conflicts_chat_message
        ON pending_conflicts(chat_id, bot_message_id)
    ''')

    # 10. persistent local-only booking overrides
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS booking_overrides (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guest TEXT NOT NULL,
            checkin TEXT NOT NULL,
            checkout TEXT NOT NULL,
            fb_name TEXT,
            fb_id TEXT,
            vehicle TEXT,
            visitors TEXT,
            amount TEXT,
            dp TEXT,
            status TEXT NOT NULL,
            source_conflict_chat_id INTEGER,
            source_conflict_message_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            cancelled_at TIMESTAMP
        )
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_booking_overrides_active_dates
        ON booking_overrides(status, checkin, checkout)
    ''')

    # 11. cached Facebook identity
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fb_user_cache (
            fb_id TEXT PRIMARY KEY,
            fb_name TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 12. owner-specified aliases for unresolved Facebook names
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fb_owner_aliases (
            fb_id TEXT PRIMARY KEY,
            alias TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 13. follow-up nudges (enforce max one nudge per sender/thread)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fb_followup_nudges (
            sender_id TEXT PRIMARY KEY,
            first_inquiry_at TEXT NOT NULL,
            first_message_preview TEXT,
            nudge_sent_at TEXT,
            nudge_message TEXT,
            disabled INTEGER DEFAULT 0,
            disabled_reason TEXT,
            closed_at TEXT,
            closed_reason TEXT,
            updated_at TEXT NOT NULL
        )
    ''')

    # Backward-compatible migration for existing table
    cursor.execute("PRAGMA table_info(fb_followup_nudges)")
    cols = {row[1] for row in cursor.fetchall()}
    if "closed_at" not in cols:
        cursor.execute("ALTER TABLE fb_followup_nudges ADD COLUMN closed_at TEXT")
    if "closed_reason" not in cols:
        cursor.execute("ALTER TABLE fb_followup_nudges ADD COLUMN closed_reason TEXT")

    # 14. payment proof records (assist owner verification, no auto-approval)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fb_payment_proofs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id TEXT NOT NULL,
            sender_name TEXT,
            image_url TEXT,
            extracted_amount TEXT,
            extracted_ref TEXT,
            expected_amount TEXT,
            expected_ref TEXT,
            mismatch INTEGER DEFAULT 0,
            notes TEXT,
            created_at TEXT NOT NULL
        )
    ''')

    conn.commit()
    conn.close()

def save_interaction(query, response):
    """Saves a successful human interaction for future few-shot learning."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO successful_interactions (guest_query, human_response, created_at)
        VALUES (?, ?, ?)
    ''', (query, response, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_top_interactions(query_text=None, limit=3):
    conn = get_db_connection()
    cursor = conn.cursor()
    if query_text:
        words = [w for w in query_text.lower().split() if len(w) > 3]
        if words:
            like_clauses = " OR ".join(["guest_query LIKE ?"] * len(words))
            params = [f"%{w}%" for w in words] + [limit]
            sql = f"SELECT guest_query, human_response FROM successful_interactions WHERE {like_clauses} ORDER BY created_at DESC LIMIT ?"
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            if rows:
                conn.close()
                return [dict(row) for row in rows]
    cursor.execute('''
        SELECT guest_query, human_response FROM successful_interactions 
        ORDER BY created_at DESC LIMIT ?''', (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_last_greeting_time(sender_id):
    """Returns the timestamp of the last greeting or None."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT last_greeted_at FROM guest_greetings WHERE sender_id = ?", (sender_id,))
    row = cursor.fetchone()
    conn.close()
    return row['last_greeted_at'] if row else None

def mark_guest_greeted(sender_id):
    """Records/Updates the greeting timestamp for a guest."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO guest_greetings (sender_id, last_greeted_at) 
        VALUES (?, ?)
        ON CONFLICT(sender_id) DO UPDATE SET last_greeted_at = excluded.last_greeted_at
    ''', (sender_id, datetime.now().isoformat()))
    conn.commit()
    conn.close()


def upsert_fb_user_cache(fb_id, fb_name):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''
        INSERT INTO fb_user_cache (fb_id, fb_name, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(fb_id) DO UPDATE SET
            fb_name = excluded.fb_name,
            updated_at = excluded.updated_at
        ''',
        (str(fb_id), str(fb_name).strip(), datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def get_cached_fb_user_name(fb_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT fb_name FROM fb_user_cache WHERE fb_id = ?", (str(fb_id),))
    row = cursor.fetchone()
    conn.close()
    return row["fb_name"] if row else None


def upsert_fb_owner_alias(fb_id, alias):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''
        INSERT INTO fb_owner_aliases (fb_id, alias, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(fb_id) DO UPDATE SET
            alias = excluded.alias,
            updated_at = excluded.updated_at
        ''',
        (str(fb_id), str(alias).strip(), datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def get_fb_owner_alias(fb_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT alias FROM fb_owner_aliases WHERE fb_id = ?", (str(fb_id),))
    row = cursor.fetchone()
    conn.close()
    return row["alias"] if row else None


# --- FOLLOW-UP NUDGE HELPERS (max one nudge per sender) ---
def _now_iso() -> str:
    return datetime.now().isoformat()


def upsert_followup_sender(sender_id: str, first_message_preview: str = ""):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = _now_iso()
    cursor.execute(
        '''
        INSERT INTO fb_followup_nudges (sender_id, first_inquiry_at, first_message_preview, nudge_sent_at, nudge_message, disabled, disabled_reason, updated_at)
        VALUES (?, ?, ?, NULL, NULL, 0, NULL, ?)
        ON CONFLICT(sender_id) DO UPDATE SET
            first_message_preview = CASE
                WHEN fb_followup_nudges.first_message_preview IS NULL OR fb_followup_nudges.first_message_preview = ''
                THEN excluded.first_message_preview
                ELSE fb_followup_nudges.first_message_preview
            END,
            updated_at = excluded.updated_at
        ''',
        (str(sender_id), now, (first_message_preview or "")[:240], now),
    )
    conn.commit()
    conn.close()


def mark_followup_nudge_sent(sender_id: str, nudge_message: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = _now_iso()
    cursor.execute(
        '''
        UPDATE fb_followup_nudges
        SET nudge_sent_at = ?,
            nudge_message = ?,
            updated_at = ?
        WHERE sender_id = ?
        ''',
        (now, (nudge_message or "")[:500], now, str(sender_id)),
    )
    conn.commit()
    conn.close()


def disable_followup_nudge(sender_id: str, reason: str = ""):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = _now_iso()
    cursor.execute(
        '''
        INSERT INTO fb_followup_nudges (
            sender_id, first_inquiry_at, first_message_preview,
            nudge_sent_at, nudge_message,
            disabled, disabled_reason,
            closed_at, closed_reason,
            updated_at
        )
        VALUES (?, ?, '', NULL, NULL, 1, ?, ?, ?, ?)
        ON CONFLICT(sender_id) DO UPDATE SET
            disabled = 1,
            disabled_reason = excluded.disabled_reason,
            closed_at = COALESCE(fb_followup_nudges.closed_at, excluded.closed_at),
            closed_reason = COALESCE(fb_followup_nudges.closed_reason, excluded.closed_reason),
            updated_at = excluded.updated_at
        ''',
        (
            str(sender_id),
            now,
            (reason or "")[:120],
            now,
            (reason or "")[:120],
            now,
        ),
    )
    conn.commit()
    conn.close()


def get_due_followup_candidates(min_age_minutes: int = 240, limit: int = 50):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT sender_id, first_inquiry_at, first_message_preview
        FROM fb_followup_nudges
        WHERE disabled = 0
          AND nudge_sent_at IS NULL
          AND first_inquiry_at <= datetime('now', ?)
        ORDER BY first_inquiry_at ASC
        LIMIT ?
        ''',
        (f'-{int(min_age_minutes)} minutes', int(limit)),
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_followup_state(sender_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT sender_id, first_inquiry_at, nudge_sent_at, disabled, disabled_reason, closed_at, closed_reason
        FROM fb_followup_nudges
        WHERE sender_id = ?
        ''',
        (str(sender_id),),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def mark_followup_closed_if_still_no_reply(sender_id: str, reason: str = "no_reply_after_single_nudge"):
    """Close lead after one nudge with no reply (non-desperate policy)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    now = _now_iso()
    cursor.execute(
        '''
        UPDATE fb_followup_nudges
        SET disabled = 1,
            disabled_reason = ?,
            closed_at = COALESCE(closed_at, ?),
            closed_reason = COALESCE(closed_reason, ?),
            updated_at = ?
        WHERE sender_id = ?
          AND nudge_sent_at IS NOT NULL
          AND closed_at IS NULL
        ''',
        ((reason or "")[:120], now, (reason or "")[:120], now, str(sender_id)),
    )
    conn.commit()
    conn.close()


def get_due_followup_close_candidates(close_after_minutes: int = 1440, limit: int = 100):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT sender_id, nudge_sent_at
        FROM fb_followup_nudges
        WHERE nudge_sent_at IS NOT NULL
          AND closed_at IS NULL
          AND nudge_sent_at <= datetime('now', ?)
        ORDER BY nudge_sent_at ASC
        LIMIT ?
        ''',
        (f'-{int(close_after_minutes)} minutes', int(limit)),
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def save_payment_proof_record(
    sender_id: str,
    sender_name: str,
    image_url: str,
    extracted_amount: str = "",
    extracted_ref: str = "",
    expected_amount: str = "",
    expected_ref: str = "",
    mismatch: int = 0,
    notes: str = "",
):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        '''
        INSERT INTO fb_payment_proofs (
            sender_id, sender_name, image_url,
            extracted_amount, extracted_ref,
            expected_amount, expected_ref,
            mismatch, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            str(sender_id),
            str(sender_name or ""),
            str(image_url or ""),
            str(extracted_amount or ""),
            str(extracted_ref or ""),
            str(expected_amount or ""),
            str(expected_ref or ""),
            int(mismatch or 0),
            str(notes or "")[:500],
            datetime.now().isoformat(),
        ),
    )
    conn.commit()
    conn.close()


# Keep other legacy functions for compatibility
def save_post(platform, content, media_path, scheduled_for, status='pending'):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('INSERT INTO posts (platform, content, media_path, scheduled_for, status) VALUES (?,?,?,?,?)', (platform, content, media_path, scheduled_for, status))
    pid = cursor.lastrowid
    conn.commit()
    conn.close()
    return pid

def get_pending_posts_for_today():
    today = datetime.now().strftime('%Y-%m-%d')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM posts WHERE status = 'pending' AND scheduled_for LIKE ?", (f"{today}%",))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def update_analytics(post_id, likes, comments, shares, reach):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('INSERT INTO analytics (post_id, likes, comments, shares, reach, last_updated) VALUES (?,?,?,?,?,?) ON CONFLICT(post_id) DO UPDATE SET likes=excluded.likes, comments=excluded.comments, shares=excluded.shares, reach=excluded.reach, last_updated=excluded.last_updated', (post_id, likes, comments, shares, reach, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def update_post_status(post_id, status):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE posts SET status = ? WHERE id = ?', (status, post_id))
    conn.commit()
    conn.close()

# --- FB BOT HELPERS ---
def check_guest_greeting(sender_id):
    """Checks if a guest needs a new greeting (First message or >3 days)."""
    last_greeted = get_last_greeting_time(sender_id)
    if not last_greeted:
        return True
    try:
        last_dt = datetime.fromisoformat(last_greeted)
        # 3-day gap rule po
        diff = (datetime.now() - last_dt).total_seconds()
        return diff > (3 * 24 * 3600)
    except:
        return True

def update_guest_greeting(sender_id):
    """Marks a guest as greeted right now po."""
    mark_guest_greeted(sender_id)
