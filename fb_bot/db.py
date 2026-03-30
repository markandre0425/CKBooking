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
