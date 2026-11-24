import flet as ft
import json, sqlite3, hashlib, os, traceback, shutil, csv
from datetime import datetime, date, timedelta

try:
    from tools import parse_egyptian_id, extract_id_from_image, format_gov_record, build_whatsapp_url
except Exception:
    import urllib.parse, re
    def parse_egyptian_id(nid):
        nid = re.sub(r"\D", "", str(nid))
        if len(nid) != 14:
            return None
        c = "19" if nid[0] == "2" else ("20" if nid[0] == "3" else None)
        if not c:
            return None
        return {
            "nid": nid,
            "birth_date": f"{c}{nid[1:3]}-{nid[3:5]}-{nid[5:7]}",
            "governorate": "مصر",
            "gender": "ذكر" if int(nid[12]) % 2 == 1 else "أنثى"
        }
    def extract_id_from_image(image_path, api_key="helloworld", side="front"):
        return {"ok": False, "text": "", "nid": "", "name": "", "address": "", "job": "", "religion": ""}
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

try:
    import flet_webview as ftwv
    HAS_WEBVIEW = True
except Exception:
    ftwv = None
    HAS_WEBVIEW = False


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
        "gov_portal_url": "https://www.digital.gov.eg",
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
    if conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0] == 0:
        conn.execute("INSERT INTO employees (id, name, pin_hash, photo_path) VALUES (1, ?, ?, '')",
                     (info.get("emp1_name", "الموظف الأول"), hash_pw("1111")))
        conn.execute("INSERT INTO employees (id, name, pin_hash, photo_path) VALUES (2, ?, ?, '')",
                     (info.get("emp2_name", "الموظف الثاني"), hash_pw("2222")))

    if conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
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
            page.title = get_setting(conn, "hotel_name", info.get("hotel_name", "إدارة الفندق"))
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
            emp_n = state["active_emp"]["name"] if state["active_emp"] else "موظف"

            exists = conn.execute(
                "SELECT id FROM gov_logs WHERE room_no=? AND national_id=? AND check_in_date=?",
                (room_no, nid.strip(), check_in)
            ).fetchone()

            if exists:
                conn.execute(
                    """UPDATE gov_logs SET guest_name=?, address=?, job=?, religion=?, phone=?, birth_date=?, gender=?, governorate=?, emp_name=?
                       WHERE id=?""",
                    (guest_name, address, job, religion, phone, b_date, gender, gov, emp_n, exists[0])
                )
            else:
                conn.execute(
                    """INSERT INTO gov_logs (room_no, guest_name, national_id, birth_date, gender, governorate, address, job, religion, phone, check_in_date, emp_name, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (room_no, guest_name, nid.strip(), b_date, gender, gov, address, job, religion, phone, check_in, emp_n, datetime.now().strftime("%Y-%m-%d %H:%M"))
                )
            conn.commit()
            return True

        def open_gov_webview(guest_data, back_fn):
            p = palette()
            url = get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "https://www.digital.gov.eg"))
            if not url.startswith("http"):
                url = "https://" + url

            if not HAS_WEBVIEW or ftwv is None:
                notify("تم فتح المتصفح الخارجي ونسخ البيانات للحافظة")
                page.launch_url(url)
                return

            wv = ftwv.WebView(url=url, expand=True)

            def auto_fill_js(e):
                g_json = json.dumps(guest_data, ensure_ascii=False)
                js_code = f"""
                (function() {{
                    const d = {g_json};
                    const inputs = document.querySelectorAll('input, textarea, select');
                    let filled = 0;
                    inputs.forEach(el => {{
                        if (el.type === 'hidden' || el.disabled || el.readOnly) return;
                        const labelText = (
                            (el.name || '') + ' ' +
                            (el.id || '') + ' ' +
                            (el.placeholder || '') + ' ' +
                            (el.getAttribute('aria-label') || '') + ' ' +
                            (el.labels && el.labels[0] ? el.labels[0].innerText : '')
                        ).toLowerCase();

                        let val = '';
                        if (labelText.includes('قومي') || labelText.includes('national') || labelText.includes('nid') || labelText.includes('ssn') || labelText.includes('هوية') || labelText.includes('id_no')) {{
                            val = d.nid || '';
                        }} else if (labelText.includes('اسم') || labelText.includes('name') || labelText.includes('guest')) {{
                            val = d.name || '';
                        }} else if (labelText.includes('عنوان') || labelText.includes('address') || labelText.includes('اقامة')) {{
                            val = d.address || '';
                        }} else if (labelText.includes('مهنة') || labelText.includes('وظيفة') || labelText.includes('job') || labelText.includes('occupation')) {{
                            val = d.job || '';
                        }} else if (labelText.includes('ديانة') || labelText.includes('religion')) {{
                            val = d.religion || '';
                        }} else if (labelText.includes('هاتف') || labelText.includes('موبايل') || labelText.includes('تليفون') || labelText.includes('phone') || labelText.includes('mobile')) {{
                            val = d.phone || '';
                        }} else if (labelText.includes('غرفة') || labelText.includes('room')) {{
                            val = String(d.room_no || '');
                        }} else if (labelText.includes('ميلاد') || labelText.includes('birth')) {{
                            val = d.birth_date || '';
                        }}

                        if (val) {{
                            el.value = val;
                            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            filled++;
                        }}
                    }});
                    return filled;
                }})();
                """
                try:
                    wv.run_javascript(js_code)
                    notify("تم حقن بيانات النزيل في خانات الصفحة!")
                except Exception:
                    notify("تعذر الحقن التلقائي في هذه الصفحة؛ استخدم أزرار النسخ السريع بالأعلى")

            quick_copy_bar = ft.Row([
                ft.OutlinedButton("الرقم القومي", icon=ft.Icons.COPY, on_click=lambda e: copy_text("الرقم القومي", guest_data.get("nid", ""))),
                ft.OutlinedButton("الاسم", icon=ft.Icons.COPY, on_click=lambda e: copy_text("الاسم", guest_data.get("name", ""))),
                ft.OutlinedButton("العنوان", icon=ft.Icons.COPY, on_click=lambda e: copy_text("العنوان", guest_data.get("address", ""))),
                ft.OutlinedButton("المهنة", icon=ft.Icons.COPY, on_click=lambda e: copy_text("المهنة", guest_data.get("job", ""))),
            ], scroll=ft.ScrollMode.AUTO, spacing=6)

            page.clean()
            page.padding = 8
            page.bgcolor = p["bg"]
            page.add(
                ft.Column([
                    ft.Row([
                        ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_color=p["text"], on_click=lambda e: back_fn()),
                        ft.Text("البوابة الحكومية (مدمجة)", size=15, weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                        ft.ElevatedButton("تعبئة تلقائية", icon=ft.Icons.AUTO_FIX_HIGH, bgcolor="#10B981", color="white", on_click=auto_fill_js),
                        ft.IconButton(icon=ft.Icons.OPEN_IN_NEW, icon_color=p["glow"], tooltip="فتح في متصفح خارجي", on_click=lambda e: page.launch_url(url))
                    ]),
                    quick_copy_bar,
                    ft.Container(content=wv, expand=True, border=ft.border.all(1, p["border"]), border_radius=8)
                ], expand=True, spacing=6)
            )
            page.update()

        def show_login():
            p = palette()
            emps = conn.execute("SELECT id, name, pin_hash, photo_path FROM employees ORDER BY id ASC").fetchall()
            selected = {"emp": emps[0]}
            pin_in = ft.TextField(label="الرقم السري (PIN)", password=True, can_reveal_password=True,
                                  keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER, width=220)
            err = ft.Text("", color="#EF4444")
            cards_row = ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=16)

            def build_emp_cards():
                cards_row.controls.clear()
                for emp in emps:
                    eid, ename, epin, ephoto = emp
                    is_sel = (selected["emp"][0] == eid)
                    avatar = ft.Image(src=ephoto, width=72, height=72, fit=ft.ImageFit.COVER,
                                      error_content=ft.Icon(ft.Icons.PERSON, size=42, color=p["glow"])) if (ephoto and os.path.exists(ephoto)) else ft.Icon(ft.Icons.PERSON, size=42, color=p["glow"])
                    cards_row.controls.append(
                        ft.Container(
                            width=135, padding=12, border_radius=16,
                            bgcolor=p["card"],
                            border=ft.border.all(2.5 if is_sel else 1, p["glow"] if is_sel else p["border"]),
                            on_click=lambda e, em=emp: (selected.update({"emp": em}), build_emp_cards(), page.update()),
                            content=ft.Column([
                                ft.Container(content=avatar, width=74, height=74, border_radius=37, alignment=ft.alignment.center,
                                             border=ft.border.all(2, p["glow"] if is_sel else p["border"])),
                                ft.Text(ename, size=14, weight=ft.FontWeight.BOLD, color=p["text"], text_align=ft.TextAlign.CENTER)
                            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
                        )
                    )

            build_emp_cards()

            def do_login(e):
                emp = selected["emp"]
                if pin_in.value and hash_pw(pin_in.value.strip()) == emp[2]:
                    state["active_emp"] = {"id": emp[0], "name": emp[1], "photo": emp[3]}
                    show_home()
                else:
                    err.value = "الرقم السري غير صحيح (الافتراضي: 1111 أو 2222)"
                    page.update()

            hotel_title = get_setting(conn, "hotel_name", info.get("hotel_name", "فندق الواحة الصغير"))
            render_screen([
                ft.Divider(height=15, color="transparent"),
                ft.Text(hotel_title, size=22, weight=ft.FontWeight.BOLD, color=p["text"], text_align=ft.TextAlign.CENTER),
                ft.Text("اختر الموظف لتسجيل بدء الوردية", size=13, color=p["sub"], text_align=ft.TextAlign.CENTER),
                cards_row,
                ft.Container(content=pin_in, alignment=ft.alignment.center),
                ft.Container(content=err, alignment=ft.alignment.center),
                ft.Container(
                    content=ft.ElevatedButton("دخول الوردية", bgcolor=p["accent"], color="white", width=220, height=46, on_click=do_login),
                    alignment=ft.alignment.center
                )
            ])

        def open_room(room_no):
            p = palette()
            row = conn.execute(
                """SELECT room_no, room_type, status, guest_name, national_id, phone, address, job, religion,
                   id_photo_path, id_back_photo_path, check_in_date, due_date, rate, paid, notes
                   FROM rooms WHERE room_no=?""",
                (room_no,)
            ).fetchone()
            _, rtype, status, gname, nid, phone, addr, job, religion, id_photo, id_back_photo, cin, due, rate, paid, notes = row

            st_dd = ft.Dropdown(
                label="حالة الغرفة", value=status,
                options=[
                    ft.dropdown.Option("vacant", "شاغرة وجاهزة (أخضر)"),
                    ft.dropdown.Option("occupied", "مشغولة بنزيل (أحمر/أزرق)"),
                    ft.dropdown.Option("cleaning", "تحتاج تنظيف / صيانة (أصفر)")
                ]
            )
            name_in = ft.TextField(label="اسم النزيل / المقيم", value=gname)
            nid_in = ft.TextField(label="الرقم القومي (14 رقم)", value=nid, keyboard_type=ft.KeyboardType.NUMBER)
            phone_in = ft.TextField(label="رقم الهاتف", value=phone, keyboard_type=ft.KeyboardType.PHONE)
            addr_in = ft.TextField(label="العنوان (من وجه البطاقة)", value=addr)
            job_in = ft.TextField(label="المهنة (من ظهر البطاقة)", value=job)
            rel_in = ft.TextField(label="الديانة (من ظهر البطاقة)", value=religion)
            rate_in = ft.TextField(label="سعر الليلة / الإيجار الشهري", value=str(rate), keyboard_type=ft.KeyboardType.NUMBER)
            paid_in = ft.TextField(label="المبلغ المدفوع حالياً", value=str(paid), keyboard_type=ft.KeyboardType.NUMBER)
            due_in = ft.TextField(label="تاريخ الاستحقاق / المغادرة (YYYY-MM-DD)", value=due or (date.today() + timedelta(days=1)).isoformat())
            notes_in = ft.TextField(label="ملاحظات الغرفة / الصيانة", value=notes, multiline=True)
            id_info_txt = ft.Text("", color=p["glow"], size=12)
            gov_badge = ft.Text("", color="#10B981", size=12, weight=ft.FontWeight.BOLD)
            photo_state = {"front": id_photo, "back": id_back_photo, "side": "front"}

            def update_id_analysis(e=None):
                parsed = parse_egyptian_id(nid_in.value)
                if parsed:
                    id_info_txt.value = f"بيانات البطاقة: {parsed['gender']} | مواليد {parsed['birth_date']} | محافظة {parsed['governorate']}"
                else:
                    id_info_txt.value = ""
                page.update()

            nid_in.on_change = update_id_analysis
            if nid:
                update_id_analysis()

            def auto_save_and_log(dest_path, side):
                today_str = cin if cin else date.today().isoformat()
                if side == "front":
                    photo_state["front"] = dest_path
                else:
                    photo_state["back"] = dest_path

                if nid_in.value and len(nid_in.value.strip()) == 14:
                    st_dd.value = "occupied"
                    conn.execute(
                        """UPDATE rooms SET status='occupied', guest_name=?, national_id=?, address=?, job=?, religion=?,
                           id_photo_path=?, id_back_photo_path=?, check_in_date=? WHERE room_no=?""",
                        (name_in.value or f"نزيل غرفة {room_no}", nid_in.value.strip(), addr_in.value or "",
                         job_in.value or "", rel_in.value or "", photo_state["front"], photo_state["back"], today_str, room_no)
                    )
                    conn.commit()
                    if register_gov_entry(
                        room_no, name_in.value or f"نزيل غرفة {room_no}", nid_in.value.strip(),
                        addr_in.value or "", phone_in.value or "", today_str, job_in.value or "", rel_in.value or ""
                    ):
                        gov_badge.value = "✓ تم التسجيل في السجل الحكومي تلقائياً!"

            def on_id_picked(e: ft.FilePickerResultEvent):
                if e.files and len(e.files) > 0:
                    src = getattr(e.files[0], "path", None)
                    if src and os.path.exists(src):
                        side = photo_state["side"]
                        ext = os.path.splitext(src)[1] or ".jpg"
                        dest = os.path.join(get_storage_dir(), f"id_{side}_r{room_no}_{int(datetime.now().timestamp())}{ext}")
                        shutil.copyfile(src, dest)
                        notify("جاري قراءة بيانات البطاقة...")
                        api_key = get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld"))
                        ocr_res = extract_id_from_image(dest, api_key, side=side)

                        if side == "front":
                            if ocr_res.get("name") and not name_in.value.strip():
                                name_in.value = ocr_res["name"]
                            if ocr_res.get("address") and not addr_in.value.strip():
                                addr_in.value = ocr_res["address"]
                            if ocr_res.get("nid"):
                                nid_in.value = ocr_res["nid"]
                                update_id_analysis()
                                auto_save_and_log(dest, "front")
                                notify("تم استخراج وجه البطاقة وتسجيل النزيل حكومياً!")
                            else:
                                photo_state["front"] = dest
                                notify("تم حفظ وجه البطاقة. تأكد من الرقم القومي يدوياً.")
                        else:
                            if ocr_res.get("job") and not job_in.value.strip():
                                job_in.value = ocr_res["job"]
                            if ocr_res.get("religion") and not rel_in.value.strip():
                                rel_in.value = ocr_res["religion"]
                            auto_save_and_log(dest, "back")
                            notify("تم استخراج المهنة والديانة من ظهر البطاقة!")
                        page.update()

            id_picker = ft.FilePicker(on_result=on_id_picked)

            def trigger_id_cam(side):
                photo_state["side"] = side
                if id_picker not in page.overlay:
                    page.overlay.append(id_picker)
                    page.update()
                id_picker.pick_files(allow_multiple=False, allowed_extensions=["png", "jpg", "jpeg"])

            def launch_embedded_gov(e):
                parsed = parse_egyptian_id(nid_in.value) or {}
                g_data = {
                    "room_no": room_no,
                    "name": name_in.value or "",
                    "nid": nid_in.value or "",
                    "address": addr_in.value or "",
                    "job": job_in.value or "",
                    "religion": rel_in.value or "",
                    "phone": phone_in.value or "",
                    "birth_date": parsed.get("birth_date", ""),
                    "governorate": parsed.get("governorate", ""),
                    "gender": parsed.get("gender", "")
                }
                open_gov_webview(g_data, lambda: open_room(room_no))

            def send_guest_whatsapp(e):
                wa_num = get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", ""))
                parsed = parse_egyptian_id(nid_in.value) or {}
                hotel_n = get_setting(conn, "hotel_name", info.get("hotel_name", "الفندق"))
                line = format_gov_record(
                    room_no, name_in.value, nid_in.value, addr_in.value,
                    phone_in.value, cin or date.today().isoformat(),
                    parsed.get("governorate", ""), parsed.get("birth_date", ""), parsed.get("gender", ""),
                    job_in.value, rel_in.value
                )
                msg = f"*إخطار نزيل - {hotel_n}*\n{line}"
                page.launch_url(build_whatsapp_url(wa_num, msg))

            def save_room(e):
                try:
                    rv = float(rate_in.value or 0)
                    pv = float(paid_in.value or 0)
                except Exception:
                    notify("يرجى إدخال أرقام صحيحة للمبالغ")
                    return
                new_cin = cin if cin else date.today().isoformat()
                if st_dd.value == "vacant":
                    conn.execute(
                        """UPDATE rooms SET status='vacant', guest_name='', national_id='', phone='', address='', job='', religion='',
                           check_in_date='', paid=0, notes=? WHERE room_no=?""",
                        (notes_in.value or "", room_no)
                    )
                else:
                    conn.execute(
                        """UPDATE rooms SET status=?, guest_name=?, national_id=?, phone=?, address=?, job=?, religion=?,
                           id_photo_path=?, id_back_photo_path=?, check_in_date=?, due_date=?, rate=?, paid=?, notes=? WHERE room_no=?""",
                        (st_dd.value, name_in.value or "", nid_in.value or "", phone_in.value or "", addr_in.value or "",
                         job_in.value or "", rel_in.value or "", photo_state["front"], photo_state["back"],
                         new_cin, due_in.value or "", rv, pv, notes_in.value or "", room_no)
                    )
                    if nid_in.value and len(nid_in.value.strip()) == 14:
                        register_gov_entry(room_no, name_in.value or "", nid_in.value.strip(), addr_in.value or "",
                                           phone_in.value or "", new_cin, job_in.value or "", rel_in.value or "")

                    diff = pv - float(paid or 0)
                    if diff > 0:
                        emp_n = state["active_emp"]["name"] if state["active_emp"] else "موظف"
                        conn.execute(
                            "INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                            (emp_n, "إيراد غرفة", diff, room_no, f"دفعة من {name_in.value}", datetime.now().strftime("%Y-%m-%d %H:%M"))
                        )
                conn.commit()
                notify(f"تم حفظ بيانات غرفة {room_no}")
                show_home()

            type_label = "إقامة دائمة" if rtype == "permanent" else "حجز يومي"
            render_screen([
                nav_header(f"غرفة {room_no} ({type_label})", show_home),
                ft.Row([
                    ft.ElevatedButton("تصوير وجه البطاقة", icon=ft.Icons.CAMERA_ALT, bgcolor="#0284C7", color="white", expand=True, on_click=lambda e: trigger_id_cam("front")),
                    ft.ElevatedButton("تصوير ظهر البطاقة", icon=ft.Icons.FLIP_CAMERA_ANDROID, bgcolor="#0369A1", color="white", expand=True, on_click=lambda e: trigger_id_cam("back")),
                ], spacing=8),
                gov_badge,
                ft.Container(
                    bgcolor=p["card"], border=ft.border.all(1, p["border"]), border_radius=12, padding=10,
                    content=ft.Column([
                        ft.Text("التسجيل الحكومي والمتابعة الفورية:", size=12, weight=ft.FontWeight.BOLD, color=p["glow"]),
                        ft.Row([
                            ft.ElevatedButton("فتح البوابة (تعبئة تلقائية)", icon=ft.Icons.WEB, bgcolor="#10B981", color="white", expand=True, on_click=launch_embedded_gov),
                            ft.ElevatedButton("إرسال واتساب", icon=ft.Icons.SEND, bgcolor="#16A34A", color="white", expand=True, on_click=send_guest_whatsapp),
                        ], spacing=8),
                        ft.Row([
                            ft.OutlinedButton("الرقم القومي", icon=ft.Icons.COPY, on_click=lambda e: copy_text("الرقم القومي", nid_in.value)),
                            ft.OutlinedButton("الاسم", icon=ft.Icons.COPY, on_click=lambda e: copy_text("الاسم", name_in.value)),
                            ft.OutlinedButton("العنوان", icon=ft.Icons.COPY, on_click=lambda e: copy_text("العنوان", addr_in.value)),
                            ft.OutlinedButton("المهنة", icon=ft.Icons.COPY, on_click=lambda e: copy_text("المهنة", job_in.value)),
                        ], wrap=True, spacing=4)
                    ], spacing=6)
                ),
                st_dd,
                name_in,
                nid_in,
                id_info_txt,
                phone_in,
                addr_in,
                ft.Row([ft.Container(job_in, expand=True), ft.Container(rel_in, expand=True)]),
                ft.Row([ft.Container(rate_in, expand=True), ft.Container(paid_in, expand=True)]),
                due_in,
                notes_in,
                ft.ElevatedButton("حفظ التعديلات", icon=ft.Icons.SAVE, bgcolor=p["accent"], color="white", height=46, on_click=save_room)
            ])

        def show_gov_logs():
            p = palette()
            logs_col = ft.Column(spacing=8)

            def get_all_logs():
                return conn.execute(
                    """SELECT id, room_no, guest_name, national_id, birth_date, gender, governorate, address, job, religion, phone, check_in_date, emp_name, created_at
                       FROM gov_logs ORDER BY id DESC LIMIT 50"""
                ).fetchall()

            def build_today_report():
                today_s = date.today().isoformat()
                rows = conn.execute(
                    """SELECT room_no, guest_name, national_id, birth_date, gender, governorate, address, job, religion, phone, check_in_date
                       FROM gov_logs WHERE check_in_date=? ORDER BY room_no ASC""", (today_s,)
                ).fetchall()
                if not rows:
                    return None, 0
                hotel_n = get_setting(conn, "hotel_name", info.get("hotel_name", "الفندق"))
                lines = [f"*كشف نزلاء {hotel_n} بتاريخ {today_s}:*"]
                for r in rows:
                    lines.append("• " + format_gov_record(r[0], r[1], r[2], r[6], r[9], r[10], r[5], r[3], r[4], r[7], r[8]))
                return "\n".join(lines), len(rows)

            def send_today_whatsapp(e):
                report, count = build_today_report()
                if not report:
                    notify("لا توجد تسجيلات جديدة بتاريخ اليوم")
                    return
                wa_num = get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", ""))
                page.launch_url(build_whatsapp_url(wa_num, report))

            def copy_all_today(e):
                report, count = build_today_report()
                if not report:
                    notify("لا توجد تسجيلات جديدة بتاريخ اليوم")
                    return
                page.set_clipboard(report)
                notify(f"تم نسخ كشف اليوم ({count} نزلاء)!")

            def export_csv(e):
                rows = get_all_logs()
                if not rows:
                    notify("السجل فارغ")
                    return
                csv_path = os.path.join(get_storage_dir(), f"gov_report_{date.today().isoformat()}.csv")
                with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    writer.writerow(["الغرفة", "الاسم", "الرقم القومي", "تاريخ الميلاد", "النوع", "المحافظة", "العنوان", "المهنة", "الديانة", "الهاتف", "تاريخ الدخول", "الموظف"])
                    for r in rows:
                        writer.writerow([r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11], r[12]])
                notify(f"تم حفظ ملف الإكسل: {os.path.basename(csv_path)}")

            def render_list():
                logs_col.controls.clear()
                rows = get_all_logs()
                if not rows:
                    logs_col.controls.append(ft.Text("لا توجد بيانات مسجلة بعد. قم بتصوير بطاقة أي نزيل داخل الغرفة.", color=p["sub"]))
                for r in rows:
                    _, rno, gname, nid, bdate, gender, gov, addr, job, rel, phone, cin, emp_n, cat = r
                    logs_col.controls.append(
                        ft.Container(
                            bgcolor=p["card"], border=ft.border.all(1, p["border"]), border_radius=10, padding=10,
                            content=ft.Column([
                                ft.Row([
                                    ft.Text(f"غرفة {rno} - {gname}", weight=ft.FontWeight.BOLD, color=p["glow"], expand=True),
                                    ft.Container(bgcolor="#065F46", padding=ft.padding.symmetric(horizontal=8, vertical=2), border_radius=6,
                                                 content=ft.Text("مسجل حكومياً", size=10, color="#A7F3D0"))
                                ]),
                                ft.Text(f"الرقم القومي: {nid} ({gender} - {gov} - مواليد {bdate})", size=12, color=p["text"], selectable=True),
                                ft.Text(f"المهنة: {job or '-'} | الديانة: {rel or '-'} | هاتف: {phone or '-'}", size=11, color=p["sub"]),
                                ft.Text(f"العنوان: {addr or 'غير مسجل'}", size=11, color=p["sub"]),
                                ft.Row([
                                    ft.Text(f"دخول: {cin} | بواسطة: {emp_n}", size=10, color=p["sub"], expand=True),
                                    ft.IconButton(ft.Icons.COPY, icon_size=18, tooltip="نسخ الرقم القومي", on_click=lambda e, n=nid: copy_text("الرقم القومي", n))
                                ])
                            ], spacing=3)
                        )
                    )
                page.update()

            render_screen([
                nav_header("السجل الحكومي التلقائي للنزلاء", show_home),
                ft.Row([
                    ft.ElevatedButton("إرسال كشف اليوم واتساب", icon=ft.Icons.SEND, bgcolor="#16A34A", color="white", expand=True, on_click=send_today_whatsapp),
                    ft.ElevatedButton("نسخ كشف اليوم", icon=ft.Icons.COPY_ALL, bgcolor=p["accent"], color="white", expand=True, on_click=copy_all_today),
                ], spacing=8),
                ft.OutlinedButton("تصدير السجل كملف إكسل (CSV)", icon=ft.Icons.DOWNLOAD, on_click=export_csv),
                logs_col
            ])
            render_list()

        def show_handover():
            p = palette()
            emp_n = state["active_emp"]["name"] if state["active_emp"] else "موظف"
            cash_in = ft.TextField(label="المبلغ النقدي المسلم في الصندوق", keyboard_type=ft.KeyboardType.NUMBER)
            note_in = ft.TextField(label="ملاحظات الوردية للموظف التالي", multiline=True)
            col = ft.Column(spacing=8)

            def load():
                col.controls.clear()
                for hid, femp, cash, nt, dt in conn.execute("SELECT id, from_emp, cash_amount, note, created_at FROM handovers ORDER BY id DESC LIMIT 15"):
                    col.controls.append(ft.Container(
                        bgcolor=p["card"], border=ft.border.all(1, p["border"]), border_radius=10, padding=10,
                        content=ft.Column([
                            ft.Row([
                                ft.Text(f"الموظف: {femp}", weight=ft.FontWeight.BOLD, color=p["glow"], expand=True),
                                ft.Text(f"العهدة: {cash:,.0f}", weight=ft.FontWeight.BOLD, color="#10B981")
                            ]),
                            ft.Text(nt or "لا توجد ملاحظات", color=p["text"], size=13),
                            ft.Text(dt, color=p["sub"], size=11)
                        ], spacing=4)
                    ))
                page.update()

            def add_handover(e):
                try:
                    cv = float(cash_in.value or 0)
                except Exception:
                    notify("أدخل مبلغاً صحيحاً")
                    return
                conn.execute("INSERT INTO handovers (from_emp, cash_amount, note, created_at) VALUES (?,?,?,?)",
                             (emp_n, cv, note_in.value or "", datetime.now().strftime("%Y-%m-%d %H:%M")))
                conn.commit()
                cash_in.value = ""
                note_in.value = ""
                notify("تم تسجيل تسليم الوردية بنجاح")
                load()

            render_screen([
                nav_header("تسليم الوردية والعهدة النقدية", show_home),
                ft.Text(f"الموظف الحالي: {emp_n}", color=p["glow"], weight=ft.FontWeight.BOLD),
                cash_in,
                note_in,
                ft.ElevatedButton("تسجيل تسليم الوردية", icon=ft.Icons.SWAP_HORIZ, bgcolor=p["accent"], color="white", on_click=add_handover),
                ft.Divider(),
                ft.Text("سجل الورديات السابقة:", weight=ft.FontWeight.BOLD, color=p["text"]),
                col
            ])
            load()

        def show_settings():
            p = palette()
            h_name = ft.TextField(label="اسم الفندق", value=get_setting(conn, "hotel_name", info.get("hotel_name", "")))
            gov_url = ft.TextField(label="رابط الموقع الحكومي", value=get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "")))
            wa_num_in = ft.TextField(label="رقم واتساب المتابعة / المدير (مثال: 201012345678)", value=get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", "")), keyboard_type=ft.KeyboardType.PHONE)
            ocr_k = ft.TextField(label="مفتاح OCR API", value=get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))

            emps = conn.execute("SELECT id, name, photo_path FROM employees ORDER BY id ASC").fetchall()
            e1_name = ft.TextField(label="اسم الموظف الأول", value=emps[0][1])
            e1_pin = ft.TextField(label="رقم سري جديد للموظف 1 (اتركه فارغاً للإبقاء)", keyboard_type=ft.KeyboardType.NUMBER)
            e2_name = ft.TextField(label="اسم الموظف الثاني", value=emps[1][1])
            e2_pin = ft.TextField(label="رقم سري جديد للموظف 2 (اتركه فارغاً للإبقاء)", keyboard_type=ft.KeyboardType.NUMBER)

            pick_target = {"emp_id": 1}

            def on_emp_photo(e: ft.FilePickerResultEvent):
                if e.files and len(e.files) > 0:
                    src = getattr(e.files[0], "path", None)
                    if src and os.path.exists(src):
                        ext = os.path.splitext(src)[1] or ".jpg"
                        dest = os.path.join(get_storage_dir(), f"emp_{pick_target['emp_id']}_{int(datetime.now().timestamp())}{ext}")
                        shutil.copyfile(src, dest)
                        conn.execute("UPDATE employees SET photo_path=? WHERE id=?", (dest, pick_target["emp_id"]))
                        conn.commit()
                        notify("تم تحديث صورة الموظف بنجاح")

            emp_picker = ft.FilePicker(on_result=on_emp_photo)

            def pick_photo(eid):
                pick_target["emp_id"] = eid
                if emp_picker not in page.overlay:
                    page.overlay.append(emp_picker)
                    page.update()
                emp_picker.pick_files(allow_multiple=False, allowed_extensions=["png", "jpg", "jpeg"])

            def save_all(e):
                set_setting(conn, "hotel_name", h_name.value.strip())
                set_setting(conn, "gov_portal_url", gov_url.value.strip())
                set_setting(conn, "gov_whatsapp_number", wa_num_in.value.strip())
                set_setting(conn, "ocr_api_key", ocr_k.value.strip())
                conn.execute("UPDATE employees SET name=? WHERE id=1", (e1_name.value.strip(),))
                conn.execute("UPDATE employees SET name=? WHERE id=2", (e2_name.value.strip(),))
                if e1_pin.value and len(e1_pin.value.strip()) >= 4:
                    conn.execute("UPDATE employees SET pin_hash=? WHERE id=1", (hash_pw(e1_pin.value.strip()),))
                if e2_pin.value and len(e2_pin.value.strip()) >= 4:
                    conn.execute("UPDATE employees SET pin_hash=? WHERE id=2", (hash_pw(e2_pin.value.strip()),))
                conn.commit()
                apply_page_props()
                notify("تم حفظ إعدادات الفندق والموظفين")
                show_home()

            render_screen([
                nav_header("إعدادات الفندق والموظفين", show_home),
                h_name, gov_url, wa_num_in, ocr_k,
                ft.Divider(),
                e1_name, e1_pin,
                ft.OutlinedButton("تغيير صورة الموظف الأول", icon=ft.Icons.IMAGE, on_click=lambda e: pick_photo(1)),
                ft.Divider(),
                e2_name, e2_pin,
                ft.OutlinedButton("تغيير صورة الموظف الثاني", icon=ft.Icons.IMAGE, on_click=lambda e: pick_photo(2)),
                ft.ElevatedButton("حفظ الإعدادات", icon=ft.Icons.SAVE, bgcolor=p["accent"], color="white", height=46, on_click=save_all)
            ])

        def show_home():
            p = palette()
            emp = state["active_emp"] or {"name": "موظف", "photo": ""}
            rooms = conn.execute("SELECT room_no, room_type, status, guest_name, due_date, rate, paid FROM rooms ORDER BY room_no ASC").fetchall()

            vacant_c = sum(1 for r in rooms if r[1] == "daily" and r[2] == "vacant")
            occ_daily_c = sum(1 for r in rooms if r[1] == "daily" and r[2] == "occupied")
            clean_c = sum(1 for r in rooms if r[2] == "cleaning")
            perm_c = sum(1 for r in rooms if r[1] == "permanent")

            alerts = []
            soon_str = (date.today() + timedelta(days=3)).isoformat()
            for rno, rtype, st, gname, due, rate, paid in rooms:
                if rtype == "permanent" and due and due <= soon_str:
                    alerts.append(f"غرفة {rno} ({gname}): موعد الإيجار {due}")

            avatar = ft.Image(src=emp["photo"], width=44, height=44, fit=ft.ImageFit.COVER,
                              error_content=ft.Icon(ft.Icons.PERSON, color=p["glow"])) if (emp["photo"] and os.path.exists(emp["photo"])) else ft.Icon(ft.Icons.PERSON, color=p["glow"])

            top_bar = ft.Row([
                ft.Container(content=avatar, width=46, height=46, border_radius=23, border=ft.border.all(2, p["glow"])),
                ft.Column([
                    ft.Text(get_setting(conn, "hotel_name", info.get("hotel_name", "فندق الواحة")), size=15, weight=ft.FontWeight.BOLD, color=p["text"]),
                    ft.Text(f"الوردية: {emp['name']}", size=12, color=p["glow"])
                ], spacing=1, expand=True),
                ft.IconButton(ft.Icons.SETTINGS, icon_color=p["sub"], tooltip="الإعدادات", on_click=lambda e: show_settings()),
                ft.IconButton(ft.Icons.PALETTE, icon_color=p["glow"], tooltip="الثيم", on_click=cycle_theme),
                ft.IconButton(ft.Icons.LOGOUT, icon_color="#EF4444", tooltip="تبديل الموظف", on_click=lambda e: show_login())
            ])

            stats_row = ft.Row([
                ft.Container(bgcolor="#1E3A8A", padding=8, border_radius=10, expand=True,
                             content=ft.Column([ft.Text(str(perm_c), size=18, weight=ft.FontWeight.BOLD, color="white"), ft.Text("مقيم دائم", size=10, color="#BFDBFE")], horizontal_alignment=ft.CrossAxisAlignment.CENTER)),
                ft.Container(bgcolor="#065F46", padding=8, border_radius=10, expand=True,
                             content=ft.Column([ft.Text(str(vacant_c), size=18, weight=ft.FontWeight.BOLD, color="white"), ft.Text("شاغرة", size=10, color="#A7F3D0")], horizontal_alignment=ft.CrossAxisAlignment.CENTER)),
                ft.Container(bgcolor="#991B1B", padding=8, border_radius=10, expand=True,
                             content=ft.Column([ft.Text(str(occ_daily_c), size=18, weight=ft.FontWeight.BOLD, color="white"), ft.Text("مشغولة", size=10, color="#FECACA")], horizontal_alignment=ft.CrossAxisAlignment.CENTER)),
                ft.Container(bgcolor="#92400E", padding=8, border_radius=10, expand=True,
                             content=ft.Column([ft.Text(str(clean_c), size=18, weight=ft.FontWeight.BOLD, color="white"), ft.Text("تنظيف", size=10, color="#FDE68A")], horizontal_alignment=ft.CrossAxisAlignment.CENTER)),
            ], spacing=6)

            action_bar = ft.Row([
                ft.ElevatedButton("السجل الحكومي", icon=ft.Icons.BADGE, bgcolor="#059669", color="white", expand=True, on_click=lambda e: show_gov_logs()),
                ft.ElevatedButton("تسليم الوردية", icon=ft.Icons.SWAP_HORIZ, bgcolor=p["accent"], color="white", expand=True, on_click=lambda e: show_handover()),
            ], spacing=8)

            def set_filter(f):
                state["filter"] = f
                show_home()

            filter_bar = ft.Row([
                ft.OutlinedButton("الكل (38)", on_click=lambda e: set_filter("all")),
                ft.OutlinedButton("الدائمين (20)", on_click=lambda e: set_filter("permanent")),
                ft.OutlinedButton("اليومية (18)", on_click=lambda e: set_filter("daily")),
                ft.OutlinedButton("تنظيف", on_click=lambda e: set_filter("cleaning")),
            ], wrap=True, spacing=6)

            grid = ft.Row(wrap=True, spacing=8, run_spacing=8, alignment=ft.MainAxisAlignment.CENTER)
            for rno, rtype, st, gname, due, rate, paid in rooms:
                if state["filter"] == "permanent" and rtype != "permanent":
                    continue
                if state["filter"] == "daily" and rtype != "daily":
                    continue
                if state["filter"] == "cleaning" and st != "cleaning":
                    continue

                if st == "cleaning":
                    bg_c, badge = "#B45309", "تنظيف"
                elif rtype == "permanent":
                    bg_c, badge = "#1D4ED8", "دائم"
                elif st == "occupied":
                    bg_c, badge = "#B91C1C", "مشغولة"
                else:
                    bg_c, badge = "#047857", "شاغرة"

                grid.controls.append(
                    ft.Container(
                        width=76, height=74, border_radius=12, bgcolor=bg_c, padding=6,
                        on_click=lambda e, rn=rno: open_room(rn),
                        content=ft.Column([
                            ft.Text(str(rno), size=18, weight=ft.FontWeight.BOLD, color="white"),
                            ft.Text(badge, size=10, color="#F8FAFC"),
                            ft.Text((gname[:8] if gname else "-"), size=9, color="#E2E8F0", max_lines=1)
                        ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=1)
                    )
                )

            controls = [top_bar, stats_row, action_bar]
            if alerts:
                controls.append(ft.Container(
                    bgcolor="#7F1D1D", padding=10, border_radius=10,
                    content=ft.Column([ft.Text("تنبيهات الإيجار المستحقة:", weight=ft.FontWeight.BOLD, color="#FCA5A5", size=12)] +
                                      [ft.Text(a, color="white", size=11) for a in alerts[:3]], spacing=2)
                ))
            controls.extend([filter_bar, grid])
            render_screen(controls)

        show_login()

    except Exception:
        page.clean()
        page.scroll = ft.ScrollMode.AUTO
        page.add(ft.Text("Error:", color="red", size=18), ft.Text(traceback.format_exc(), color="white", size=11, selectable=True))
        page.update()


ft.app(target=main, assets_dir="assets")
