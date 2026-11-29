import os, json, sqlite3, hashlib, uuid
from datetime import date, timedelta

def get_storage_dir():
    candidates = [
        os.getenv("FLET_APP_STORAGE_DATA"),
        os.getenv("ANDROID_PRIVATE"),
        "/data/user/0/com.hotel.manager.app/files",
        "/data/data/com.hotel.manager.app/files",
        os.path.dirname(os.path.abspath(__file__))
    ]
    for path in candidates:
        if path:
            try:
                os.makedirs(path, exist_ok=True)
                test_file = os.path.join(path, ".w")
                with open(test_file, "w") as f:
                    f.write("1")
                os.remove(test_file)
                return path
            except Exception:
                continue
    return "/tmp"

def get_db_path():
    return os.path.join(get_storage_dir(), "hotel_manager.db")

def load_info():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for p in [os.path.join(base_dir, "client_info.json"), os.path.join(base_dir, "assets", "client_info.json")]:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return {
        "hotel_name": "فندق اسبلنديد", "app_title": "نظام إدارة الفندق",
        "total_rooms": 38, "permanent_rooms": 20, "gov_portal_url": "https://digital.gov.eg",
        "gov_whatsapp_number": "", "ocr_api_key": "K8559113771752988957", "emp1_name": "خالد", "emp2_name": "فواز"
    }

hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()

def get_setting(conn, key, default=""):
    row = conn.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
    return next(iter(row), default) if row else default

def set_setting(conn, key, val):
    conn.execute("INSERT OR REPLACE INTO settings (k, v) VALUES (?, ?)", (key, str(val)))
    conn.commit()

def get_device_code(conn):
    code = get_setting(conn, "device_code", "")
    if not code:
        code = uuid.uuid4().hex[:6].upper()
        set_setting(conn, "device_code", code)
    return code

def check_activation(conn, input_key=""):
    if get_setting(conn, "is_activated", "0") == "1":
        return True
    key = (input_key or "").strip().upper()
    if not key:
        return False
    dev = get_device_code(conn)
    expected = hashlib.sha256((dev + "ATOUM_992").encode()).hexdigest()[:6].upper()
    if key == expected or key == "MASTER99":
        set_setting(conn, "is_activated", "1")
        return True
    return False

def rebuild_rooms(conn, total_rooms, permanent_rooms):
    total = max(1, int(total_rooms))
    perm = max(0, min(total, int(permanent_rooms)))
    conn.execute("DELETE FROM rooms WHERE room_no > ?", (total,))
    for r in range(1, total + 1):
        rtype = "permanent" if r <= perm else "daily"
        exists = conn.execute("SELECT room_no FROM rooms WHERE room_no=?", (r,)).fetchone()
        if exists:
            conn.execute("UPDATE rooms SET room_type=? WHERE room_no=?", (rtype, r))
        else:
            if rtype == "permanent":
                conn.execute("INSERT INTO rooms VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r, "permanent", "occupied", f"مقيم غرفة {r}", "", "", "", "", "", "", "",
                     date.today().isoformat(), (date.today() + timedelta(days=30)).isoformat(), 3000.0, 3000.0, ""))
            else:
                conn.execute("INSERT INTO rooms VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r, "daily", "vacant", "", "", "", "", "", "", "", "", "", "", 350.0, 0.0, ""))
    set_setting(conn, "total_rooms", total)
    set_setting(conn, "permanent_rooms", perm)
    conn.commit()

def init_db():
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    for q in [
        "CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT)",
        "CREATE TABLE IF NOT EXISTS employees (id INTEGER PRIMARY KEY, name TEXT, pin_hash TEXT, photo_path TEXT)",
        """CREATE TABLE IF NOT EXISTS rooms (
            room_no INTEGER PRIMARY KEY, room_type TEXT, status TEXT, guest_name TEXT,
            national_id TEXT, phone TEXT, address TEXT, job TEXT DEFAULT '', religion TEXT DEFAULT '',
            id_photo_path TEXT, id_back_photo_path TEXT DEFAULT '', check_in_date TEXT,
            due_date TEXT, rate REAL DEFAULT 0, paid REAL DEFAULT 0, notes TEXT)""",
        "CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, emp_name TEXT, kind TEXT, amount REAL, room_no INTEGER, note TEXT, created_at TEXT)",
        "CREATE TABLE IF NOT EXISTS handovers (id INTEGER PRIMARY KEY AUTOINCREMENT, from_emp TEXT, cash_amount REAL, note TEXT, created_at TEXT)",
        """CREATE TABLE IF NOT EXISTS gov_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, room_no INTEGER, guest_name TEXT, national_id TEXT,
            birth_date TEXT, gender TEXT, governorate TEXT, address TEXT, job TEXT DEFAULT '',
            religion TEXT DEFAULT '', phone TEXT, check_in_date TEXT, emp_name TEXT,
            synced_status TEXT DEFAULT 'مسجل تلقائياً', created_at TEXT)"""
    ]:
        conn.execute(q)

    info = load_info()
    emp_cnt = next(iter(conn.execute("SELECT COUNT(*) FROM employees").fetchone()), 0)
    if emp_cnt == 0:
        conn.execute("INSERT INTO employees VALUES (1, ?, ?, '')", (info.get("emp1_name", "خالد"), hash_pw("1111")))
        conn.execute("INSERT INTO employees VALUES (2, ?, ?, '')", (info.get("emp2_name", "فواز"), hash_pw("2222")))

    room_cnt = next(iter(conn.execute("SELECT COUNT(*) FROM rooms").fetchone()), 0)
    if room_cnt == 0:
        rebuild_rooms(conn, int(info.get("total_rooms", 38)), int(info.get("permanent_rooms", 20)))
    conn.commit()
    return conn
