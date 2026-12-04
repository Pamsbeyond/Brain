import os, json, sqlite3, hashlib, uuid
from datetime import date, timedelta

def get_storage_dir():
    for path in ["/storage/emulated/0/Download", os.path.expanduser("~/Downloads"), os.getcwd()]:
        try:
            if os.path.isdir(path) and os.access(path, os.W_OK):
                return path
        except Exception:
            pass
    d = os.path.join(os.path.expanduser("~"), "hotel_reports")
    os.makedirs(d, exist_ok=True)
    return d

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

def get_logo_path(conn=None):
    if conn:
        custom = get_setting(conn, "custom_logo_path", "")
        if custom and os.path.exists(custom):
            return custom
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for p in [os.path.join(base_dir, "assets", "icon.png"), os.path.join(base_dir, "icon.png")]:
        if os.path.exists(p):
            return p
    return ""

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
        "gov_whatsapp_number": "", "manager_whatsapp": "",
        "ocr_api_key": "K8559113771752988957", "emp1_name": "خالد", "emp2_name": "فواز"
    }

hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()

def get_setting(conn, key, default=""):
    row = conn.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
    return row[0] if row else default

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
    if key == expected:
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
                conn.execute("INSERT INTO rooms (room_no, room_type, status, guest_name, check_in_date, due_date, rate, paid, room_label, floor_name) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (r, "permanent", "occupied", f"مقيم غرفة {r}", date.today().isoformat(),
                     (date.today() + timedelta(days=30)).isoformat(), 3000.0, 3000.0, f"غرفة {r}", "الدور الأول"))
            else:
                conn.execute("INSERT INTO rooms (room_no, room_type, status, guest_name, rate, paid, room_label, floor_name) VALUES (?,?,?,?,?,?,?,?)",
                    (r, "daily", "vacant", "", 350.0, 0.0, f"غرفة {r}", "الدور الأول"))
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
            due_date TEXT, rate REAL DEFAULT 0, paid REAL DEFAULT 0, notes TEXT,
            room_label TEXT DEFAULT '', floor_name TEXT DEFAULT '')""",
        "CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, emp_name TEXT, kind TEXT, amount REAL, room_no INTEGER, note TEXT, created_at TEXT)",
        "CREATE TABLE IF NOT EXISTS handovers (id INTEGER PRIMARY KEY AUTOINCREMENT, from_emp TEXT, cash_amount REAL, note TEXT, created_at TEXT)",
        "CREATE TABLE IF NOT EXISTS shift_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, emp_name TEXT, room_label TEXT, note_text TEXT, is_resolved INTEGER DEFAULT 0, created_at TEXT)",
        """CREATE TABLE IF NOT EXISTS gov_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, room_no INTEGER, guest_name TEXT, national_id TEXT,
            birth_date TEXT, gender TEXT, governorate TEXT, address TEXT, job TEXT DEFAULT '',
            religion TEXT DEFAULT '', phone TEXT, check_in_date TEXT, emp_name TEXT,
            synced_status TEXT DEFAULT 'مسجل تلقائياً', created_at TEXT)"""
    ]:
        conn.execute(q)

    # ترقية الجداول القديمة تلقائياً بدون فقدان البيانات
    for col_sql in [
        "ALTER TABLE rooms ADD COLUMN room_label TEXT DEFAULT ''",
        "ALTER TABLE rooms ADD COLUMN floor_name TEXT DEFAULT ''",
    ]:
        try:
            conn.execute(col_sql)
        except Exception:
            pass

    info = load_info()
    emp_cnt = conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
    if emp_cnt == 0:
        conn.execute("INSERT INTO employees VALUES (1, ?, ?, '')", (info.get("emp1_name", "خالد"), hash_pw("1111")))
        conn.execute("INSERT INTO employees VALUES (2, ?, ?, '')", (info.get("emp2_name", "فواز"), hash_pw("2222")))

    room_cnt = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    if room_cnt == 0:
        rebuild_rooms(conn, int(info.get("total_rooms", 38)), int(info.get("permanent_rooms", 20)))
    conn.commit()
    return conn
# --- دوال النسخة التجريبية المحصنة (Demo) ---
MAX_DEMO_ACTIONS = 3

def _get_hidden_counter_path():
    base = get_storage_dir()
    return os.path.join(base, ".htl_sys_cache.dat")

def _read_hidden_count() -> int:
    try:
        p = _get_hidden_counter_path()
        if os.path.exists(p):
            with open(p, "r") as f:
                return int(f.read().strip() or 0)
    except Exception:
        pass
    return 0

def _write_hidden_count(val: int):
    try:
        with open(_get_hidden_counter_path(), "w") as f:
            f.write(str(val))
    except Exception:
        pass

def get_demo_remaining(conn) -> int:
    db_used = int(get_setting(conn, "demo_used_count", "0") or 0)
    hid_used = _read_hidden_count()
    actual_used = max(db_used, hid_used)
    return max(0, MAX_DEMO_ACTIONS - actual_used)

def can_use_demo(conn) -> bool:
    if check_activation(conn):
        return True
    return get_demo_remaining(conn) > 0

def increment_demo_usage(conn):
    if not check_activation(conn):
        db_used = int(get_setting(conn, "demo_used_count", "0") or 0)
        hid_used = _read_hidden_count()
        new_used = max(db_used, hid_used) + 1
        set_setting(conn, "demo_used_count", str(new_used))
        _write_hidden_count(new_used)
