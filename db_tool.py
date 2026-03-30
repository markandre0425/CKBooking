import sqlite3
import sys
import json
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "fb_bot"))

from db_paths import get_db_path

def run_query(query, db_path):
    if not os.path.exists(db_path):
        print(f"Error: Database file '{db_path}' not found.")
        return

    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Support multiple statements if separated by ;
        if ";" in query and not query.strip().endswith(";"):
             # Simple heuristic: if it contains ; but doesn't end with it, might be multiple
             pass 

        cursor.execute(query)
        
        upper_query = query.strip().upper()
        if upper_query.startswith("SELECT") or upper_query.startswith("PRAGMA") or upper_query.startswith("EXPLAIN"):
            rows = cursor.fetchall()
            results = [dict(row) for row in rows]
            print(json.dumps(results, indent=2, default=str))
        else:
            conn.commit()
            print(json.dumps({"status": "success", "rows_affected": cursor.rowcount}))
        
        conn.close()
    except Exception as e:
        print(json.dumps({"status": "error", "message": str(e)}))

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 db_tool.py '<sql_query>' [db_path]")
        sys.exit(1)
    
    sql_query = sys.argv[1]
    # Default to the canonical booking DB unless a path is supplied explicitly.
    target_db = sys.argv[2] if len(sys.argv) > 2 else str(get_db_path())
    
    run_query(sql_query, target_db)
