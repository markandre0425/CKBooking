import sqlite3
import os
from datetime import datetime

DB_PATH = "/home/andre/CKBOOKING/ck_booking.db"

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Sets up the three specific tables: posts, analytics, context."""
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
    
    conn.commit()
    conn.close()

def save_post(platform, content, media_path, scheduled_for, status='pending'):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO posts (platform, content, media_path, scheduled_for, status)
        VALUES (?, ?, ?, ?, ?)
    ''', (platform, content, media_path, scheduled_for, status))
    post_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return post_id

def get_pending_posts_for_today():
    today = datetime.now().strftime('%Y-%m-%d')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM posts 
        WHERE status = 'pending' 
        AND scheduled_for LIKE ?
    ''', (f"{today}%",))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_top_posts(limit=3):
    """Rank posts by engagement score: (likes + comments * 2 + shares * 3)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT p.content, a.likes, a.comments, a.shares 
        FROM posts p
        JOIN analytics a ON p.id = a.post_id
        ORDER BY (a.likes + a.comments * 2 + a.shares * 3) DESC
        LIMIT ?
    ''', (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def update_analytics(post_id, likes, comments, shares, reach):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO analytics (post_id, likes, comments, shares, reach, last_updated)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(post_id) DO UPDATE SET
            likes = excluded.likes,
            comments = excluded.comments,
            shares = excluded.shares,
            reach = excluded.reach,
            last_updated = excluded.last_updated
    ''', (post_id, likes, comments, shares, reach, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def update_post_status(post_id, status):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE posts SET status = ? WHERE id = ?', (status, post_id))
    conn.commit()
    conn.close()

def get_week_context(start_date, end_date):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM context 
        WHERE event_date BETWEEN ? AND ?
    ''', (start_date, end_date))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_design_id_by_headline(headline):
    """Checks for an existing canva_design_id by headline."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT canva_design_id FROM news_events WHERE headline = ?', (headline,))
    row = cursor.fetchone()
    conn.close()
    return row["canva_design_id"] if row else None

def save_news_event(headline, design_id, sentiment_score, status='pending'):
    """Stores metadata for a news event and its associated design."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO news_events (headline, canva_design_id, sentiment_score, status, created_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(headline) DO UPDATE SET
            canva_design_id = excluded.canva_design_id,
            sentiment_score = excluded.sentiment_score,
            status = excluded.status,
            created_at = excluded.created_at
    ''', (headline, design_id, sentiment_score, status, datetime.now().isoformat()))
    conn.commit()
    conn.close()
