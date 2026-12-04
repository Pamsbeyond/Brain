import sqlite3
import os

# هذا السطر يضمن الوصول لقاعدة البيانات سواء على الكمبيوتر أو الأندرويد بدون أخطاء
def get_db_path(db_name="hotel.db"):
    return db_name

MAX_DEMO_ACTIONS = 3

def init_demo_table(db_path="hotel.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS demo_tracker (
            id INTEGER PRIMARY KEY,
            actions_count INTEGER DEFAULT 0
        )
    """)
    cursor.execute("INSERT OR IGNORE INTO demo_tracker (id, actions_count) VALUES (1, 0)")
    conn.commit()
    conn.close()

def get_remaining_actions(db_path="hotel.db") -> int:
    init_demo_table(db_path)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT actions_count FROM demo_tracker WHERE id = 1")
    row = cursor.fetchone()
    used = row[0] if row else 0
    conn.close()
    return max(0, MAX_DEMO_ACTIONS - used)

def can_perform_action(db_path="hotel.db") -> bool:
    return get_remaining_actions(db_path) > 0

def record_demo_action(db_path="hotel.db"):
    init_demo_table(db_path)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("UPDATE demo_tracker SET actions_count = actions_count + 1 WHERE id = 1")
    conn.commit()
    conn.close()
