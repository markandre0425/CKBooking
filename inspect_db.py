import sqlite3
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "fb_bot"))

from db_paths import get_db_path

def inspect_db():
    try:
        conn = sqlite3.connect(get_db_path())
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        tables = ['posts', 'analytics', 'context', 'news_events']
        
        for table in tables:
            print(f"\n{'='*20} {table.upper()} (Latest 3) {'='*20}")
            try:
                cursor.execute(f"SELECT * FROM {table} ORDER BY rowid DESC LIMIT 3")
                rows = cursor.fetchall()
                if not rows:
                    print(f"No records found in '{table}'.")
                for row in rows:
                    # Convert to dict for cleaner printing
                    row_dict = dict(row)
                    # Truncate content for readability
                    if 'content' in row_dict and row_dict['content']:
                        if len(row_dict['content']) > 100:
                            row_dict['content'] = row_dict['content'][:100] + "..."
                    print(json.dumps(row_dict, indent=2))
            except sqlite3.OperationalError as e:
                print(f"Table '{table}' might not exist or error: {e}")
        
        conn.close()
    except Exception as e:
        print(f"Error accessing database: {e}")

if __name__ == "__main__":
    inspect_db()
