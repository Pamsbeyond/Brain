import sys, types, os, traceback

if "certifi" not in sys.modules:
    _c = types.ModuleType("certifi")
    _c.where = lambda: ""
    sys.modules["certifi"] = _c

def log_crash(err_text):
    for path in ["/sdcard/Download/hotel_crash.txt", os.path.join(os.path.expanduser("~"), "hotel_crash.txt")]:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(err_text)
            break
        except Exception:
            pass

try:
    import flet as ft
    import json, sqlite3, hashlib, shutil, csv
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
                return f"https://wa.me/{clean_phone}?text={encoded_msg}"
            return f"https://wa.me/?text={encoded_msg}"

    def get_storage_dir():
    for env_key in ["FLET_APP_STORAGE_DATA", "ANDROID_PRIVATE", "HOME"]:
        val = os.getenv(env_key)
        if val and os.path.exists(val):
            return val
    fallback = os.path.join(os.path.expanduser("~"), "hotel_data")
    os.makedirs(fallback, exist_ok=True)
    return fallback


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
            "hotel_name": "فندق اسبلنديد",
            "app_title": "نظام إدارة الفندق",
            "total_rooms": 38,
            "permanent_rooms": 20,
            "gov_portal_url": "https://www.digital.gov.eg",
            "gov_whatsapp_number": "",
            "ocr_api_key": "helloworld",
            "emp1_name": "خالد",
            "emp2_name": "فواز"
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
                         (info.get("emp1_name", "خالد"), hash_pw("1111")))
            conn.execute("INSERT INTO employees (id, name, pin_hash, photo_path) VALUES (2, ?, ?, '')",
                         (info.get("emp2_name", "فواز"), hash_pw("2222")))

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
        return row[0] if row else default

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
                try:
                    sb = ft.SnackBar(ft.Text(str(msg)))
                    page.snack_bar = sb
                    sb.open = True
                    page.update()
                except Exception:
                    pass

            def copy_text(label, val):
                if val:
                    page.set_clipboard(str(val))
                    notify(f"تم نسخ {label}")
                else:
                    notify(f"لا يوجد {label} لنسخه")

            def palette():
                if state["theme"] == "light":
                    return {"bg": "#F1F5F9", "card": "#FFFFFF", "border": "#CBD5E1", "text": "#0F172A", "sub": "#475569", "accent": "#2563EB"}
                return {"bg": "#081226", "card": "#101E38", "border": "#1E3A6E", "text": "#F8FAFC", "sub": "#94A3B8", "accent": "#38BDF8"}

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
                nid = (nid or "").strip()
                if len(nid) != 14:
                    return False
                parsed = parse_egyptian_id(nid) or {}
                conn.execute(
                    """INSERT INTO gov_logs (room_no, guest_name, national_id, birth_date, gender, governorate,
                       address, job, religion, phone, check_in_date, emp_name, synced_status, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (room_no, guest_name, nid, parsed.get("birth_date", ""), parsed.get("gender", ""),
                     parsed.get("governorate", ""), address, job, religion, phone, check_in,
                     state["active_emp"] or "", "مسجل تلقائياً", datetime.now().strftime("%Y-%m-%d %H:%M"))
                )
                conn.commit()
                return True

            def show_login():
                p = palette()
                emps = conn.execute("SELECT id, name, pin_hash FROM employees").fetchall()
                selected_emp = {"data": emps[0] if emps else (1, "موظف", hash_pw("1111"))}
                pin_field = ft.TextField(label="الرقم السري (PIN)", password=True, can_reveal_password=True,
                                         keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER)

                emp_dropdown = ft.Dropdown(
                    label="اختر الموظف",
                    value=str(selected_emp["data"][0]),
                    options=[ft.dropdown.Option(str(e[0]), e[1]) for e in emps],
                    on_change=lambda e: selected_emp.update({"data": next(x for x in emps if str(x[0]) == e.control.value)})
                )

                def do_login(e):
                    if hash_pw((pin_field.value or "").strip()) == selected_emp["data"][2]:
                        state["active_emp"] = selected_emp["data"][1]
                        show_home()
                    else:
                        notify("الرقم السري غير صحيح!")

                hotel_title = get_setting(conn, "hotel_name", info.get("hotel_name", "إدارة الفندق"))
                render_screen([
                    ft.Container(height=30),
                    ft.Icon(ft.Icons.APARTMENT, size=64, color=p["accent"]),
                    ft.Text(hotel_title, size=24, weight=ft.FontWeight.BOLD, color=p["text"], text_align=ft.TextAlign.CENTER),
                    ft.Text("تسجيل دخول الوردية", size=14, color=p["sub"], text_align=ft.TextAlign.CENTER),
                    ft.Container(
                        padding=16, bgcolor=p["card"], border_radius=12, border=ft.border.all(1, p["border"]),
                        content=ft.Column([
                            emp_dropdown,
                            pin_field,
                            ft.ElevatedButton("دخول", icon=ft.Icons.LOGIN, on_click=do_login, width=300, height=45)
                        ], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
                    )
                ])

            def show_home():
                p = palette()
                rows = conn.execute("SELECT room_no, room_type, status, guest_name, paid, rate FROM rooms ORDER BY room_no").fetchall()

                def status_color(rtype, st):
                    if st == "cleaning":
                        return "#D97706"
                    if st == "occupied":
                        return "#2563EB" if rtype == "permanent" else "#DC2626"
                    return "#16A34A"

                def status_label(rtype, st):
                    if st == "cleaning":
                        return "تنظيف"
                    if st == "occupied":
                        return "دائم" if rtype == "permanent" else "مشغولة"
                    return "شاغرة"

                filtered = []
                for r in rows:
                    if state["filter"] == "all":
                        filtered.append(r)
                    elif state["filter"] == "vacant" and r[2] == "vacant":
                        filtered.append(r)
                    elif state["filter"] == "occupied" and r[2] == "occupied":
                        filtered.append(r)
                    elif state["filter"] == "cleaning" and r[2] == "cleaning":
                        filtered.append(r)

                grid = ft.GridView(runs_count=3, max_extent=130, child_aspect_ratio=1.05, spacing=8, run_spacing=8)
                for r_no, r_type, st, g_name, paid, rate in filtered:
                    bg_c = status_color(r_type, st)
                    grid.controls.append(
                        ft.Container(
                            bgcolor=bg_c, border_radius=10, padding=8,
                            on_click=lambda e, num=r_no: show_room_detail(num),
                            content=ft.Column([
                                ft.Text(f"غرفة {r_no}", size=16, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                                ft.Text(status_label(r_type, st), size=11, color="#F8FAFC"),
                                ft.Text(g_name[:12] if g_name else "-", size=11, color="#E2E8F0", max_lines=1)
                            ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)
                        )
                    )

                def set_filter(f):
                    state["filter"] = f
                    show_home()

                render_screen([
                    ft.Row([
                        ft.Text(f"مرحباً، {state['active_emp']}", size=16, weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                        ft.IconButton(ft.Icons.BRIGHTNESS_6, icon_color=p["accent"], on_click=cycle_theme),
                        ft.IconButton(ft.Icons.LOGOUT, icon_color="#EF4444", on_click=lambda e: show_login())
                    ]),
                    ft.Row([
                        ft.ElevatedButton("الكاشير", icon=ft.Icons.POINT_OF_SALE, on_click=lambda e: show_cashier(), expand=True),
                        ft.ElevatedButton("السجل الحكومي", icon=ft.Icons.ASSIGNMENT_IND, on_click=lambda e: show_gov_logs(), expand=True),
                    ], spacing=8),
                    ft.Row([
                        ft.ElevatedButton("الإعدادات", icon=ft.Icons.SETTINGS, on_click=lambda e: show_settings(), expand=True),
                        ft.ElevatedButton("تصدير CSV", icon=ft.Icons.DOWNLOAD, on_click=lambda e: export_csv(), expand=True),
                    ], spacing=8),
                    ft.Row([
                        ft.TextButton("الكل", on_click=lambda e: set_filter("all")),
                        ft.TextButton("شاغرة", on_click=lambda e: set_filter("vacant")),
                        ft.TextButton("مشغولة", on_click=lambda e: set_filter("occupied")),
                        ft.TextButton("تنظيف", on_click=lambda e: set_filter("cleaning")),
                    ], alignment=ft.MainAxisAlignment.SPACE_AROUND),
                    grid
                ])

            def show_room_detail(room_no):
                p = palette()
                r = conn.execute("SELECT * FROM rooms WHERE room_no=?", (room_no,)).fetchone()

                status_dd = ft.Dropdown(
                    label="حالة الغرفة", value=r[2],
                    options=[
                        ft.dropdown.Option("vacant", "شاغرة"),
                        ft.dropdown.Option("occupied", "مشغولة"),
                        ft.dropdown.Option("cleaning", "تحتاج تنظيف / صيانة"),
                    ]
                )
                name_tf = ft.TextField(label="اسم النزيل", value=r[3] or "", expand=True)
                nid_tf = ft.TextField(label="الرقم القومي (14 رقم)", value=r[4] or "", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
                phone_tf = ft.TextField(label="رقم الهاتف", value=r[5] or "", keyboard_type=ft.KeyboardType.PHONE, expand=True)
                addr_tf = ft.TextField(label="العنوان", value=r[6] or "", expand=True)
                job_tf = ft.TextField(label="المهنة", value=r[7] or "", expand=True)
                rel_tf = ft.TextField(label="الديانة", value=r[8] or "", expand=True)
                rate_tf = ft.TextField(label="سعر الإقامة", value=str(r[13] or 0), keyboard_type=ft.KeyboardType.NUMBER, expand=True)
                paid_tf = ft.TextField(label="المبلغ المدفوع الآن", value="0", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
                notes_tf = ft.TextField(label="ملاحظات", value=r[15] or "")

                def on_ocr_front(e: ft.FilePickerResultEvent):
                    if not e.files:
                        return
                    notify("جاري قراءة وجه البطاقة...")
                    res = extract_id_from_image(e.files[0].path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
                    if res.get("ok"):
                        if res.get("nid"):
                            nid_tf.value = res["nid"]
                        if res.get("name"):
                            name_tf.value = res["name"]
                        if res.get("address"):
                            addr_tf.value = res["address"]
                        page.update()
                        notify("تم استخراج بيانات الوجه بنجاح")
                    else:
                        notify("تعذرت القراءة، تأكد من وضوح الصورة والإنترنت")

                def on_ocr_back(e: ft.FilePickerResultEvent):
                    if not e.files:
                        return
                    notify("جاري قراءة ظهر البطاقة...")
                    res = extract_id_back_from_image(e.files[0].path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
                    if res.get("ok"):
                        if res.get("job"):
                            job_tf.value = res["job"]
                        if res.get("religion"):
                            rel_tf.value = res["religion"]
                        page.update()
                        notify("تم استخراج بيانات الظهر بنجاح")
                    else:
                        notify("تعذرت القراءة من ظهر البطاقة")

                fp_front = ft.FilePicker(on_result=on_ocr_front)
                fp_back = ft.FilePicker(on_result=on_ocr_back)
                page.overlay.extend([fp_front, fp_back])

                def save_room(e):
                    try:
                        rate_val = float(rate_tf.value or 0)
                        new_paid = float(paid_tf.value or 0)
                    except ValueError:
                        notify("يرجى إدخال أرقام صحيحة في خانات المبالغ")
                        return

                    total_paid = (r[14] or 0) + new_paid
                    checkin = r[11] if r[11] else date.today().isoformat()
                    if status_dd.value == "vacant":
                        checkin = ""
                        total_paid = 0

                    conn.execute(
                        """UPDATE rooms SET status=?, guest_name=?, national_id=?, phone=?, address=?, job=?, religion=?,
                           check_in_date=?, rate=?, paid=?, notes=? WHERE room_no=?""",
                        (status_dd.value, (name_tf.value or "").strip(), (nid_tf.value or "").strip(), (phone_tf.value or "").strip(),
                         (addr_tf.value or "").strip(), (job_tf.value or "").strip(), (rel_tf.value or "").strip(), checkin,
                         rate_val, total_paid, (notes_tf.value or "").strip(), room_no)
                    )

                    if new_paid > 0:
                        conn.execute(
                            "INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                            (state["active_emp"], "income", new_paid, room_no, f"تحصيل غرفة {room_no} - {name_tf.value}", datetime.now().strftime("%Y-%m-%d %H:%M"))
                        )

                    if status_dd.value == "occupied" and len((nid_tf.value or "").strip()) == 14:
                        register_gov_entry(room_no, (name_tf.value or "").strip(), (nid_tf.value or "").strip(), (addr_tf.value or "").strip(),
                                           (phone_tf.value or "").strip(), checkin, (job_tf.value or "").strip(), (rel_tf.value or "").strip())

                    conn.commit()
                    notify("تم حفظ بيانات الغرفة بنجاح")
                    show_home()

                def checkout_room(e):
                    conn.execute(
                        """UPDATE rooms SET status='cleaning', guest_name='', national_id='', phone='', address='',
                           job='', religion='', check_in_date='', paid=0, notes='' WHERE room_no=?""",
                        (room_no,)
                    )
                    conn.commit()
                    notify("تم تسجيل المغادرة وتحويل الغرفة للتنظيف")
                    show_home()

                gov_url = get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "https://digital.gov.eg"))
                wa_num = get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", ""))

                def get_record_txt():
                    parsed = parse_egyptian_id(nid_tf.value) or {}
                    return format_gov_record(
                        room_no, name_tf.value, nid_tf.value, addr_tf.value, phone_tf.value,
                        r[11] or date.today().isoformat(), parsed.get("governorate", ""),
                        parsed.get("birth_date", ""), parsed.get("gender", ""), job_tf.value, rel_tf.value
                    )

                render_screen([
                    nav_header(f"تفاصيل غرفة {room_no} ({'دائم' if r[1]=='permanent' else 'يومي'})", show_home),
                    ft.Row([
                        ft.ElevatedButton("قراءة وجه البطاقة", icon=ft.Icons.CAMERA_ALT, on_click=lambda e: fp_front.pick_files(allow_multiple=False), expand=True),
                        ft.ElevatedButton("قراءة ظهر البطاقة", icon=ft.Icons.FLIP_CAMERA_ANDROID, on_click=lambda e: fp_back.pick_files(allow_multiple=False), expand=True),
                    ], spacing=8),
                    status_dd,
                    ft.Row([name_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("الاسم", name_tf.value))]),
                    ft.Row([nid_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("الرقم القومي", nid_tf.value))]),
                    ft.Row([phone_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("الهاتف", phone_tf.value))]),
                    ft.Row([addr_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("العنوان", addr_tf.value))]),
                    ft.Row([job_tf, rel_tf]),
                    ft.Text(f"إجمالي المدفوع سابقاً: {r[14] or 0} ج.م", color=p["accent"], weight=ft.FontWeight.BOLD),
                    ft.Row([rate_tf, paid_tf]),
                    notes_tf,
                    ft.Row([
                        ft.ElevatedButton("نسخ السجل الكامل", icon=ft.Icons.CONTENT_COPY, on_click=lambda e: copy_text("السجل", get_record_txt()), expand=True),
                        ft.ElevatedButton("إرسال واتساب", icon=ft.Icons.SEND, on_click=lambda e: page.launch_url(build_whatsapp_url(wa_num, get_record_txt())), expand=True),
                    ], spacing=8),
                    ft.ElevatedButton("فتح البوابة الحكومية", icon=ft.Icons.OPEN_IN_BROWSER, on_click=lambda e: page.launch_url(gov_url), width=400),
                    ft.Row([
                        ft.ElevatedButton("حفظ التعديلات", icon=ft.Icons.SAVE, bgcolor="#16A34A", color="#FFFFFF", on_click=save_room, expand=True),
                        ft.ElevatedButton("تسجيل مغادرة", icon=ft.Icons.EXIT_TO_APP, bgcolor="#DC2626", color="#FFFFFF", on_click=checkout_room, expand=True),
                    ], spacing=8)
                ])

            def show_cashier():
                p = palette()
                last_ho = conn.execute("SELECT created_at FROM handovers ORDER BY id DESC LIMIT 1").fetchone()
                since = last_ho[0] if last_ho else "2000-01-01 00:00"

                inc, = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at > ?", (since,)).fetchone()
                exp, = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at > ?", (since,)).fetchone()
                net = inc - exp

                exp_amount = ft.TextField(label="قيمة المصروف", keyboard_type=ft.KeyboardType.NUMBER)
                exp_note = ft.TextField(label="بيان المصروف (كهرباء، صيانة، نظافة...)")

                def add_expense(e):
                    try:
                        val = float(exp_amount.value or 0)
                    except ValueError:
                        notify("أدخل مبلغاً صحيحاً")
                        return
                    if val <= 0:
                        return
                    conn.execute(
                        "INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                        (state["active_emp"], "expense", val, 0, (exp_note.value or "").strip() or "مصروف عام", datetime.now().strftime("%Y-%m-%d %H:%M"))
                    )
                    conn.commit()
                    notify("تم تسجيل المصروف")
                    show_cashier()

                def handover_shift(e):
                    conn.execute(
                        "INSERT INTO handovers (from_emp, cash_amount, note, created_at) VALUES (?,?,?,?)",
                        (state["active_emp"], net, f"تسليم وردية صافي {net}", datetime.now().strftime("%Y-%m-%d %H:%M"))
                    )
                    conn.commit()
                    notify("تم إغلاق الوردية وتسليم العهدة بنجاح")
                    show_home()

                txs = conn.execute("SELECT emp_name, kind, amount, note, created_at FROM transactions ORDER BY id DESC LIMIT 15").fetchall()
                tx_list = [
                    ft.Container(
                        padding=8, bgcolor=p["card"], border_radius=8,
                        content=ft.Text(
                            f"{'➕' if t[1]=='income' else '➖'} {t[2]} ج.م | {t[3]} ({t[0]} - {t[4]})",
                            color="#22C55E" if t[1] == "income" else "#F87171", size=12
                        )
                    ) for t in txs
                ]

                render_screen([
                    nav_header("الكاشير وحاسبة الوردية", show_home),
                    ft.Container(
                        padding=14, bgcolor=p["card"], border_radius=10,
                        content=ft.Column([
                            ft.Text(f"إجمالي التحصيل: {inc} ج.م", color="#22C55E", size=16, weight=ft.FontWeight.BOLD),
                            ft.Text(f"إجمالي المصروفات: {exp} ج.م", color="#F87171", size=16, weight=ft.FontWeight.BOLD),
                            ft.Divider(),
                            ft.Text(f"صافي العهدة بالصندوق: {net} ج.م", color=p["accent"], size=18, weight=ft.FontWeight.BOLD),
                        ])
                    ),
                    exp_amount,
                    exp_note,
                    ft.Row([
                        ft.ElevatedButton("تسجيل مصروف", icon=ft.Icons.REMOVE_CIRCLE, on_click=add_expense, expand=True),
                        ft.ElevatedButton("تسليم الوردية", icon=ft.Icons.CHECK_CIRCLE, bgcolor="#2563EB", color="#FFFFFF", on_click=handover_shift, expand=True),
                    ], spacing=8),
                    ft.Text("آخر الحركات المالية:", color=p["text"], weight=ft.FontWeight.BOLD),
                    *tx_list
                ])

            def show_gov_logs():
                p = palette()
                logs = conn.execute("SELECT room_no, guest_name, national_id, governorate, birth_date, check_in_date, emp_name FROM gov_logs ORDER BY id DESC LIMIT 30").fetchall()
                items = [
                    ft.Container(
                        padding=10, bgcolor=p["card"], border_radius=8, border=ft.border.all(1, p["border"]),
                        content=ft.Row([
                            ft.Column([
                                ft.Text(f"غرفة {l[0]} - {l[1]}", weight=ft.FontWeight.BOLD, color=p["text"]),
                                ft.Text(f"قومي: {l[2]} | {l[3]} | دخول: {l[5]}", size=12, color=p["sub"])
                            ], expand=True),
                            ft.IconButton(ft.Icons.COPY, icon_color=p["accent"], on_click=lambda e, nid=l[2]: copy_text("الرقم القومي", nid))
                        ])
                    ) for l in logs
                ]
                render_screen([
                    nav_header("السجل الحكومي للنزلاء", show_home),
                    *(items if items else [ft.Text("لا توجد سجلات بعد", color=p["sub"])])
                ])

            def show_settings():
                hotel_tf = ft.TextField(label="اسم الفندق", value=get_setting(conn, "hotel_name", info.get("hotel_name", "")))
                gov_url_tf = ft.TextField(label="رابط الموقع الحكومي", value=get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "")))
                wa_tf = ft.TextField(label="رقم واتساب الإرسال", value=get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", "")))
                api_tf = ft.TextField(label="مفتاح OCR API", value=get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))

                emps = conn.execute("SELECT id, name FROM employees ORDER BY id").fetchall()
                emp1_tf = ft.TextField(label="اسم الموظف الأول", value=emps[0][1] if len(emps) > 0 else "")
                pin1_tf = ft.TextField(label="رقم سري جديد للموظف الأول (اتركه فارغاً للإبقاء)", password=True)
                emp2_tf = ft.TextField(label="اسم الموظف الثاني", value=emps[1][1] if len(emps) > 1 else "")
                pin2_tf = ft.TextField(label="رقم سري جديد للموظف الثاني (اتركه فارغاً للإبقاء)", password=True)

                def save_settings(e):
                    set_setting(conn, "hotel_name", (hotel_tf.value or "").strip())
                    set_setting(conn, "gov_portal_url", (gov_url_tf.value or "").strip())
                    set_setting(conn, "gov_whatsapp_number", (wa_tf.value or "").strip())
                    set_setting(conn, "ocr_api_key", (api_tf.value or "").strip())

                    if (emp1_tf.value or "").strip():
                        conn.execute("UPDATE employees SET name=? WHERE id=1", (emp1_tf.value.strip(),))
                    if (pin1_tf.value or "").strip():
                        conn.execute("UPDATE employees SET pin_hash=? WHERE id=1", (hash_pw(pin1_tf.value.strip()),))
                    if (emp2_tf.value or "").strip():
                        conn.execute("UPDATE employees SET name=? WHERE id=2", (emp2_tf.value.strip(),))
                    if (pin2_tf.value or "").strip():
                        conn.execute("UPDATE employees SET pin_hash=? WHERE id=2", (hash_pw(pin2_tf.value.strip()),))

                    conn.commit()
                    apply_page_props()
                    notify("تم حفظ الإعدادات")
                    show_home()

                render_screen([
                    nav_header("إعدادات النظام والموظفين", show_home),
                    hotel_tf, gov_url_tf, wa_tf, api_tf,
                    ft.Divider(),
                    emp1_tf, pin1_tf,
                    emp2_tf, pin2_tf,
                    ft.ElevatedButton("حفظ الإعدادات", icon=ft.Icons.SAVE, on_click=save_settings, width=400)
                ])

            def export_csv():
                try:
                    out_path = os.path.join(get_storage_dir(), f"hotel_logs_{date.today().isoformat()}.csv")
                    logs = conn.execute("SELECT * FROM gov_logs").fetchall()
                    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
                        w = csv.writer(f)
                        w.writerow(["ID", "الغرفة", "الاسم", "الرقم القومي", "الميلاد", "النوع", "المحافظة", "العنوان", "المهنة", "الديانة", "الهاتف", "الدخول", "الموظف", "الحالة", "التاريخ"])
                        w.writerows(logs)
                    notify(f"تم التصدير إلى: {out_path}")
                except Exception as ex:
                    notify(f"خطأ في التصدير: {ex}")

            show_login()

        except Exception:
            err = traceback.format_exc()
            log_crash(err)
            page.clean()
            page.add(ft.Text(f"حدث خطأ في التطبيق:
{err}", color="red", selectable=True))
            page.update()

    ft.app(target=main)

except Exception:
    log_crash(traceback.format_exc())
    raise
