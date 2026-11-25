import flet as ft
import json, sqlite3, hashlib, os, traceback, shutil, csv
from datetime import datetime, date, timedelta

try:
    from tools import parse_egyptian_id, extract_id_from_image, extract_id_back_from_image, format_gov_record, build_whatsapp_url
except Exception:
    import urllib.parse, re
    def parse_egyptian_id(nid):
        nid = re.sub(r"\D", "", str(nid))
        if len(nid) != 14:
            return None
        c = "19" if nid.startswith("2") else ("20" if nid.startswith("3") else None)
        if not c:
            return None
        gender_digit = int(nid[12:13])
        return {
            "nid": nid,
            "birth_date": f"{c}{nid[1:3]}-{nid[3:5]}-{nid[5:7]}",
            "governorate": "مصر",
            "gender": "ذكر" if gender_digit % 2 == 1 else "أنثى"
        }
    def extract_id_from_image(image_path, api_key="helloworld"):
        return {"ok": False, "text": "", "nid": "", "name": "", "address": ""}
    def extract_id_back_from_image(image_path, api_key="helloworld"):
        return {"ok": False, "job": "", "religion": ""}
    def format_gov_record(room_no, guest_name, nid, address, phone, check_in, gov_name="", birth_date="", gender="", job="", religion=""):
        return (
            f"غرفة: {room_no} | الاسم: {guest_name} | الرقم القومي: {nid} | "
            f"الميلاد: {birth_date} | النوع: {gender} | المحافظة: {gov_name} | "
            f"العنوان: {address} | المهنة: {job} | الديانة: {religion} | "
            f"الهاتف: {phone} | الدخول: {check_in}"
        )
    def build_whatsapp_url(phone_number, message_text):
        clean_phone = re.sub(r"\D", "", str(phone_number))
        encoded_msg = urllib.parse.quote(message_text)
        if clean_phone:
            return f"https://wa.me{clean_phone}?text={encoded_msg}"
        return f"https://wa.me?text={encoded_msg}"

HAS_WEBVIEW = hasattr(ft, "WebView")


def get_storage_dir():
    storage = os.getenv("FLET_APP_STORAGE_DATA")
    if storage and os.path.exists(storage):
        return storage
    return os.path.dirname(os.path.abspath(__file__))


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
        "hotel_name": "فندق الواحة الصغير",
        "app_title": "إدارة الفندق",
        "total_rooms": 38,
        "permanent_rooms": 20,
        "gov_portal_url": "https://digital.gov.eg",
        "gov_whatsapp_number": "",
        "ocr_api_key": "helloworld",
        "emp1_name": "الموظف الأول",
        "emp2_name": "الموظف الثاني"
    }


hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()


def init_db():
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    for q in [
        "CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT)",
        """CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY,
            name TEXT,
            pin_hash TEXT,
            photo_path TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS rooms (
            room_no INTEGER PRIMARY KEY,
            room_type TEXT,
            status TEXT,
            guest_name TEXT,
            national_id TEXT,
            phone TEXT,
            address TEXT,
            job TEXT DEFAULT '',
            religion TEXT DEFAULT '',
            id_photo_path TEXT,
            id_back_photo_path TEXT DEFAULT '',
            check_in_date TEXT,
            due_date TEXT,
            rate REAL DEFAULT 0,
            paid REAL DEFAULT 0,
            notes TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            emp_name TEXT,
            kind TEXT,
            amount REAL,
            room_no INTEGER,
            note TEXT,
            created_at TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS handovers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_emp TEXT,
            cash_amount REAL,
            note TEXT,
            created_at TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS gov_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_no INTEGER,
            guest_name TEXT,
            national_id TEXT,
            birth_date TEXT,
            gender TEXT,
            governorate TEXT,
            address TEXT,
            job TEXT DEFAULT '',
            religion TEXT DEFAULT '',
            phone TEXT,
            check_in_date TEXT,
            emp_name TEXT,
            synced_status TEXT DEFAULT 'مسجل تلقائياً',
            created_at TEXT
        )"""
    ]:
        conn.execute(q)

    for alter_q in [
        "ALTER TABLE rooms ADD COLUMN job TEXT DEFAULT ''",
        "ALTER TABLE rooms ADD COLUMN religion TEXT DEFAULT ''",
        "ALTER TABLE rooms ADD COLUMN id_back_photo_path TEXT DEFAULT ''",
        "ALTER TABLE gov_logs ADD COLUMN job TEXT DEFAULT ''",
        "ALTER TABLE gov_logs ADD COLUMN religion TEXT DEFAULT ''"
    ]:
        try:
            conn.execute(alter_q)
        except Exception:
            pass

    info = load_info()
    emp_count, = conn.execute("SELECT COUNT(*) FROM employees").fetchone()
    if emp_count == 0:
        conn.execute("INSERT INTO employees (id, name, pin_hash, photo_path) VALUES (1, ?, ?, '')",
                     (info.get("emp1_name", "الموظف الأول"), hash_pw("1111")))
        conn.execute("INSERT INTO employees (id, name, pin_hash, photo_path) VALUES (2, ?, ?, '')",
                     (info.get("emp2_name", "الموظف الثاني"), hash_pw("2222")))

    room_count, = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()
    if room_count == 0:
        total = int(info.get("total_rooms", 38))
        perm = int(info.get("permanent_rooms", 20))
        for r in range(1, total + 1):
            if r <= perm:
                conn.execute(
                    """INSERT INTO rooms (room_no, room_type, status, guest_name, national_id, phone, address, job, religion,
                       id_photo_path, id_back_photo_path, check_in_date, due_date, rate, paid, notes)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (r, "permanent", "occupied", f"مقيم غرفة {r}", "", "", "", "", "", "", "",
                     date.today().isoformat(), (date.today() + timedelta(days=30)).isoformat(), 3000.0, 3000.0, "")
                )
            else:
                conn.execute(
                    """INSERT INTO rooms (room_no, room_type, status, guest_name, national_id, phone, address, job, religion,
                       id_photo_path, id_back_photo_path, check_in_date, due_date, rate, paid, notes)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (r, "daily", "vacant", "", "", "", "", "", "", "", "", "", "", 350.0, 0.0, "")
                )
    conn.commit()
    return conn


def get_setting(conn, key, default=""):
    row = conn.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
    if row:
        val, = row
        return val
    return default


def set_setting(conn, key, val):
    conn.execute("INSERT OR REPLACE INTO settings (k, v) VALUES (?, ?)", (key, str(val)))
    conn.commit()


def main(page: ft.Page):
    try:
        conn = init_db()
        info = load_info()
        state = {
            "theme": get_setting(conn, "theme", "navy"),
            "active_emp": None,
            "filter": "all"
        }

        def apply_page_props():
            page.title = str(get_setting(conn, "hotel_name", info.get("hotel_name", "إدارة الفندق")))
            page.rtl = True
            page.theme_mode = ft.ThemeMode.LIGHT if state["theme"] == "light" else ft.ThemeMode.DARK

        apply_page_props()

        def notify(msg):
            page.open(ft.SnackBar(ft.Text(msg)))

        def copy_text(label, val):
            if val:
                page.set_clipboard(str(val))
                notify(f"تم نسخ {label}")
            else:
                notify(f"لا يوجد {label} لنسخه")

        def palette():
            if state["theme"] == "light":
                return {"bg": "#F1F5F9", "card": "#FFFFFF", "border": "#CBD5E1", "text": "#0F172A", "sub": "#475569", "accent": "#2563EB", "glow": "#0284C7"}
            return {"bg": "#081226", "card": "#101E38", "border": "#1E3A6E", "text": "#F8FAFC", "sub": "#94A3B8", "accent": "#38BDF8", "glow": "#0EA5E9"}

        def cycle_theme(e=None):
            state["theme"] = "light" if state["theme"] == "navy" else "navy"
            set_setting(conn, "theme", state["theme"])
            apply_page_props()
            show_home()

        def render_screen(controls):
            p = palette()
            page.clean()
            page.padding = 14
            page.bgcolor = p["bg"]
            page.add(ft.Column(controls, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True))
            page.update()

        def nav_header(title, back_fn):
            p = palette()
            return ft.Row([
                ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_color=p["text"], on_click=lambda e: back_fn()),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=p["text"], expand=True)
            ])

        def register_gov_entry(room_no, guest_name, nid, address, phone, check_in, job="", religion=""):
            if not nid or len(nid.strip()) != 14:
                return False
            parsed = parse_egyptian_id(nid) or {}
            b_date = parsed.get("birth_date", "")
            gender = parsed.get("gender", "")
            gov = parsed.get("governorate", "")
