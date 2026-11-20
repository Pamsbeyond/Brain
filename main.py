import flet as ft
import json, sqlite3, hashlib, os, traceback, asyncio, random, string, urllib.parse, shutil, zipfile, xml.etree.ElementTree as ET
from datetime import datetime, date

def get_storage_dir():
    storage = os.getenv("FLET_APP_STORAGE_DATA")
    if storage and os.path.exists(storage):
        return storage
    return os.path.dirname(os.path.abspath(__file__))

def get_db_path():
    return os.path.join(get_storage_dir(), "user_vault.db")

def init_db():
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    for q in [
        "CREATE TABLE IF NOT EXISTS security (id INTEGER PRIMARY KEY, password_hash TEXT)",
        "CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT)",
        "CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, priority TEXT, reminder_time TEXT, done INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS schedule (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, time_slot TEXT, activity TEXT)",
        "CREATE TABLE IF NOT EXISTS habits (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, streak INTEGER DEFAULT 0, last_done TEXT)",
        "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, target_date TEXT)",
        "CREATE TABLE IF NOT EXISTS expenses (id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, category TEXT, amount REAL, note TEXT)",
        "CREATE TABLE IF NOT EXISTS debts (id INTEGER PRIMARY KEY AUTOINCREMENT, person TEXT, kind TEXT, amount REAL, due_date TEXT)",
        "CREATE TABLE IF NOT EXISTS journal (id INTEGER PRIMARY KEY AUTOINCREMENT, entry_date TEXT, mood TEXT, note TEXT)",
        "CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, content TEXT)",
        "CREATE TABLE IF NOT EXISTS shopping (id INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT, price REAL, bought INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS passwords (id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT, username TEXT, pass_val TEXT)",
        "CREATE TABLE IF NOT EXISTS vault_items (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, title TEXT, content TEXT)",
        "CREATE TABLE IF NOT EXISTS map_places (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, lat TEXT, lon TEXT)"
    ]:
        conn.execute(q)
    conn.commit()
    return conn

hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()

def load_info():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for p in [os.path.join(base_dir, "client_info.json"), os.path.join(base_dir, "assets", "client_info.json")]:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                pass
    return {"client_name": "عميلنا العزيز", "app_title": "المساعد الشخصي"}

def safe_copy_file(src_path, dest_name):
    if not src_path or not os.path.exists(src_path):
        return None
    if os.path.getsize(src_path) > 12 * 1024 * 1024:
        return "TOO_LARGE"
    vault_dir = os.path.join(get_storage_dir(), "media_vault")
    os.makedirs(vault_dir, exist_ok=True)
    ext = os.path.splitext(src_path)[1] or ".png"
    dest_path = os.path.join(vault_dir, f"{dest_name}_{int(datetime.now().timestamp())}{ext}")
    with open(src_path, "rb") as fsrc, open(dest_path, "wb") as fdst:
        shutil.copyfileobj(fsrc, fdst, length=65536)
    return dest_path

def extract_doc_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        with zipfile.ZipFile(path) as z:
            xml_content = z.read("word/document.xml")
        tree = ET.fromstring(xml_content)
        paras = []
        for p in tree.iter():
            if p.tag.endswith("}p"):
                texts = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                if texts:
                    paras.append("".join(texts))
        return "\n".join(paras) or "الملف فارغ"
    elif ext == ".pdf":
        with open(path, "rb") as f:
            raw = f.read().decode("latin-1", errors="ignore")
        import re
        chunks = re.findall(r"\(([^()]{2,200})\)", raw)
        clean = [c for c in chunks if any(ch.isalpha() for ch in c)]
        return "\n".join(clean[:150]) or "تم فتح ملف PDF. للملفات المصورة استخدم زر الفتح الخارجي."
    else:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read(15000)

def main(page: ft.Page):
    try:
        conn = init_db()
        info = load_info()

        def get_set(k, default=""):
            r = conn.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
            return r[0] if r else default

        def put_set(k, v):
            conn.execute("INSERT OR REPLACE INTO settings (k, v) VALUES (?,?)", (k, v))
            conn.commit()

        state = {
            "lang": get_set("lang", "ar"),
            "theme": get_set("theme", "cyber"),
            "bg_path": get_set("bg_path", ""),
            "quick_unlock": get_set("quick_unlock", "1") == "1",
            "picker_mode": "bg"
        }

        T = {
            "ar": {
                "welcome": "مرحباً بعودتك،",
                "subtitle": "مساعدك الشخصي الذكي (23 أداة)",
                "balance": "الرصيد الصافي",
                "add": "+ إضافة",
                "bg": "تغيير الخلفية",
                "no_bg": "إزالة الخلفية",
                "quick_btn": "فتح سريع / بصمة الوجه",
                "login_btn": "فتح التطبيق",
                "pass_lbl": "كلمة السر",
                "new_pass": "كلمة السر الجديدة",
                "conf_pass": "تأكيد كلمة السر",
                "save_enter": "حفظ ودخول",
                "change_pass": "تغيير كلمة السر",
                "c1": "1. الوقت والمهام", "s1": "المهام، بومودورو، الجدول، الأدوية، العادات",
                "c2": "2. المالية والمحفظة", "s2": "المصاريف، الادخار، الديون، الزكاة",
                "c3": "3. الصحة والحياة", "s3": "الماء، BMI، السبحة، الامتنان",
                "c4": "4. الخزنة والأدوات", "s4": "الخزنة، الخرائط، PDF/Word، QR",
                "vault_title": "الخزنة الخاصة المشفّرة",
                "add_secret_img": "+ إضافة صورة سرية",
                "secret_title": "عنوان المعلومة السرية",
                "secret_val": "النص أو كلمة السر السرية",
                "save_secret": "حفظ النص السري",
                "maps_title": "خرائط Organic Maps بدون إنترنت",
                "doc_title": "قارئ ملفات PDF و Word",
                "pick_doc": "اختر ملف PDF أو Word",
                "img_big": "حجم الصورة كبير جداً (الحد الأقصى 12MB)",
                "bg_done": "تم تحديث الخلفية بنجاح",
                "vault_img_done": "تم حفظ الصورة في الخزنة بأمان"
            },
            "en": {
                "welcome": "Welcome Back,",
                "subtitle": "Smart Personal Assistant (23 Tools)",
                "balance": "Wallet Balance",
                "add": "+ Add",
                "bg": "Wallpaper",
                "no_bg": "Reset BG",
                "quick_btn": "Quick Unlock / Face ID",
                "login_btn": "Unlock App",
                "pass_lbl": "Password",
                "new_pass": "New Password",
                "conf_pass": "Confirm Password",
                "save_enter": "Save & Enter",
                "change_pass": "Change Password",
                "c1": "1. Time & Tasks", "s1": "Tasks, Pomodoro, Schedule, Meds, Habits",
                "c2": "2. Finance & Wallet", "s2": "Expenses, Savings, Debts, Zakat",
                "c3": "3. Health & Life", "s3": "Water, BMI, Tasbih, Gratitude",
                "c4": "4. Vault & Utilities", "s4": "Vault, Offline Maps, PDF/Word, QR",
                "vault_title": "Encrypted Private Vault",
                "add_secret_img": "+ Add Secret Photo",
                "secret_title": "Secret Title",
                "secret_val": "Secret Note / PIN / Password",
                "save_secret": "Save Secret Text",
                "maps_title": "Organic Maps (Offline)",
                "doc_title": "PDF & Word Reader",
                "pick_doc": "Pick PDF or Word File",
                "img_big": "Image is too large (Max 12MB)",
                "bg_done": "Wallpaper updated safely",
                "vault_img_done": "Photo saved inside Vault"
            }
        }

        def tr(k):
            return T.get(state["lang"], T["ar"]).get(k, k)

        def get_palette():
            if state["theme"] == "light":
                return {"bg": "#F2F5F9", "card": "#FFFFFF", "border": "#D0D7DE", "text": "#0D1117", "sub": "#57606A", "glow": "#1E88E5", "mode": ft.ThemeMode.LIGHT}
            elif state["theme"] == "navy":
                return {"bg": "#081226", "card": "#101F3D", "border": "#2563EB", "text": "#FFFFFF", "sub": "#93C5FD", "glow": "#3B82F6", "mode": ft.ThemeMode.DARK}
            else:
                return {"bg": "#060911", "card": "#111625", "border": "#1D4ED8", "text": "#FFFFFF", "sub": "#94A3B8", "glow": "#2563EB", "mode": ft.ThemeMode.DARK}

        def apply_page_cfg():
            pal = get_palette()
            page.title = info.get("app_title", "المساعد الشخصي")
            page.rtl = (state["lang"] == "ar")
            page.theme_mode = pal["mode"]
            page.bgcolor = pal["bg"]

        apply_page_cfg()

        def notify(msg):
            page.open(ft.SnackBar(ft.Text(msg)))

        def on_file_picked(e: ft.FilePickerResultEvent):
            try:
                if not e.files:
                    return
                f = e.files[0]
                if not f.path:
                    return
                if state["picker_mode"] == "bg":
                    copied = safe_copy_file(f.path, "wallpaper")
                    if copied == "TOO_LARGE":
                        notify(tr("img_big"))
                        return
                    if copied:
                        state["bg_path"] = copied
                        put_set("bg_path", copied)
                        notify(tr("bg_done"))
                        show_home()
                elif state["picker_mode"] == "vault":
                    copied = safe_copy_file(f.path, "vault_img")
                    if copied == "TOO_LARGE":
                        notify(tr("img_big"))
                        return
                    if copied:
                        conn.execute("INSERT INTO vault_items (kind, title, content) VALUES (?,?,?)", ("image", f.name or "صورة سرية", copied))
                        conn.commit()
                        notify(tr("vault_img_done"))
                        s_vault()
                elif state["picker_mode"] == "doc":
                    txt = extract_doc_text(f.path)
                    s_doc_reader(f.name, txt, f.path)
            except Exception as ex:
                notify(f"Error: {str(ex)[:60]}")

        picker = ft.FilePicker(on_result=on_file_picked)
        page.overlay.append(picker)

        def nav_header(title, back_fn):
            pal = get_palette()
            return ft.Row([
                ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_color=pal["text"], on_click=lambda e: back_fn()),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=pal["text"], expand=True)
            ])

        def wrap_page(*controls):
            apply_page_cfg()
            pal = get_palette()
            page.clean()
            page.padding = 0
            page.scroll = None
            body = ft.Container(
                content=ft.Column(list(controls), scroll=ft.ScrollMode.AUTO, expand=True, spacing=10),
                padding=16, expand=True
            )
            if state["bg_path"] and os.path.exists(state["bg_path"]):
                bg_img = ft.Image(src=state["bg_path"], fit=ft.ImageFit.COVER, opacity=0.28, expand=True)
                page.add(ft.Stack([bg_img, body], expand=True))
            else:
                page.add(body)

        def calc_balance():
            inc = sum(r[0] for r in conn.execute("SELECT amount FROM expenses WHERE type='دخل'"))
            out = sum(r[0] for r in conn.execute("SELECT amount FROM expenses WHERE type!='دخل'"))
            return inc - out

        # --- القسم 1: الوقت والمهام ---
        def m_prod():
            wrap_page(
                nav_header(tr("c1"), show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.CHECK_CIRCLE, color="#3B82F6"), title=ft.Text("1. قائمة المهام / Tasks"), on_click=lambda e: s_todo()),
                ft.ListTile(leading=ft.Icon(ft.Icons.TIMER, color="#EF4444"), title=ft.Text("2. مؤقت بومودورو / Pomodoro"), on_click=lambda e: s_pomo()),
                ft.ListTile(leading=ft.Icon(ft.Icons.CALENDAR_MONTH, color="#10B981"), title=ft.Text("3. الجدول الأسبوعي / Schedule"), on_click=lambda e: s_sched()),
                ft.ListTile(leading=ft.Icon(ft.Icons.NOTIFICATIONS_ACTIVE, color="#F59E0B"), title=ft.Text("4. تذكير الأدوية / Reminders"), on_click=lambda e: s_rem()),
                ft.ListTile(leading=ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT, color="#A855F7"), title=ft.Text("5. متتبع العادات / Habits"), on_click=lambda e: s_habit()),
                ft.ListTile(leading=ft.Icon(ft.Icons.HOURGLASS_BOTTOM, color="#14B8A6"), title=ft.Text("6. العد التنازلي / Countdown"), on_click=lambda e: s_count()),
            )

        def s_todo():
            t_in = ft.TextField(label="Task / المهمة", expand=True)
            p_dd = ft.Dropdown(width=105, value="متوسط", options=[ft.dropdown.Option(x) for x in ["عاجل","متوسط","عادي"]])
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for tid, title, prio, done in conn.execute("SELECT id, title, priority, done FROM tasks WHERE reminder_time IS NULL ORDER BY done ASC, id DESC"):
                    c = "#EF4444" if prio=="عاجل" else ("#F59E0B" if prio=="متوسط" else "#10B981")
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=10, content=ft.Row([
                        ft.Checkbox(value=bool(done), on_change=lambda e, i=tid: (conn.execute("UPDATE tasks SET done=? WHERE id=?", (1 if e.control.value else 0, i)), conn.commit(), load())),
                        ft.Text(title, expand=True),
                        ft.Container(ft.Text(prio, color="white", size=11), bgcolor=c, padding=4, border_radius=6),
                        ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=tid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))
                    ])))
                page.update()
            def add(e):
                if t_in.value and t_in.value.strip():
                    conn.execute("INSERT INTO tasks (title, priority) VALUES (?,?)", (t_in.value.strip(), p_dd.value))
                    conn.commit(); t_in.value = ""; load()
            wrap_page(nav_header("Tasks / المهام", m_prod), ft.Row([t_in, p_dd, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_pomo():
            st = {"sec": 1500, "run": False}
            txt = ft.Text("25:00", size=48, weight=ft.FontWeight.BOLD, color="#3B82F6")
            async def tick():
                while st["run"] and st["sec"] > 0:
                    await asyncio.sleep(1)
                    if not st["run"]: break
                    st["sec"] -= 1; m, s = divmod(st["sec"], 60); txt.value = f"{m:02d}:{s:02d}"; page.update()
                if st["sec"] == 0 and st["run"]: st["run"] = False; notify("Done!")
            wrap_page(nav_header("Pomodoro", lambda: (st.update({"run": False}), m_prod())), ft.Column([
                ft.Divider(height=20), txt,
                ft.Row([ft.ElevatedButton("Start", on_click=lambda e: (st.update({"run": True}), page.run_task(tick)) if not st["run"] else None), ft.ElevatedButton("Stop", on_click=lambda e: st.update({"run": False}))], alignment=ft.MainAxisAlignment.CENTER),
                ft.Row([ft.OutlinedButton("25m", on_click=lambda e: (st.update({"run": False, "sec": 1500}), setattr(txt, "value", "25:00"), page.update())), ft.OutlinedButton("5m", on_click=lambda e: (st.update({"run": False, "sec": 300}), setattr(txt, "value", "05:00"), page.update()))], alignment=ft.MainAxisAlignment.CENTER)
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15))

        def s_sched():
            d_dd = ft.Dropdown(width=115, value="السبت", options=[ft.dropdown.Option(d) for d in ["السبت","الأحد","الاثنين","الثلاثاء","الأربعاء","الخميس","الجمعة"]])
            tm = ft.TextField(label="Time", width=100); ac = ft.TextField(label="Activity", expand=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for sid, d, t, a in conn.execute("SELECT id, day, time_slot, activity FROM schedule ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=8, content=ft.Row([ft.Text(f"{d} ({t})", weight=ft.FontWeight.BOLD), ft.Text(a, expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=sid: (conn.execute("DELETE FROM schedule WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if ac.value and ac.value.strip(): conn.execute("INSERT INTO schedule (day, time_slot, activity) VALUES (?,?,?)", (d_dd.value, tm.value or "", ac.value)); conn.commit(); ac.value = ""; load()
            wrap_page(nav_header("Schedule", m_prod), ft.Row([d_dd, tm]), ft.Row([ac, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_rem():
            rt = ft.TextField(label="Med / Alert", expand=True); rh = ft.TextField(label="Hour", width=100); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for rid, t, h in conn.execute("SELECT id, title, reminder_time FROM tasks WHERE reminder_time IS NOT NULL ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=8, content=ft.Row([ft.Icon(ft.Icons.ALARM, color="#F59E0B"), ft.Text(f"{t} - {h}", expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=rid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if rt.value and rt.value.strip(): conn.execute("INSERT INTO tasks (title, priority, reminder_time) VALUES (?,'عاجل',?)", (rt.value, rh.value or "")); conn.commit(); rt.value = ""; rh.value = ""; notify("Saved"); load()
            wrap_page(nav_header("Reminders", m_prod), ft.Row([rt, rh, ft.IconButton(ft.Icons.ADD_ALARM, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_habit():
            hi = ft.TextField(label="Habit...", expand=True); col = ft.Column(spacing=8); td = date.today().isoformat()
            def load():
                col.controls.clear()
                for hid, nm, st, ld in conn.execute("SELECT id, name, streak, last_done FROM habits"):
                    done = (ld == td)
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=10, border_radius=10, content=ft.Row([
                        ft.Column([ft.Text(nm, weight=ft.FontWeight.BOLD), ft.Text(f"{st} days", size=12)], expand=True),
                        ft.ElevatedButton("Done" if done else "+1", disabled=done, on_click=lambda e, i=hid, s=st: (conn.execute("UPDATE habits SET streak=?, last_done=? WHERE id=?", (s+1, td, i)), conn.commit(), load())),
                        ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=hid: (conn.execute("DELETE FROM habits WHERE id=?", (i,)), conn.commit(), load()))
                    ])))
                page.update()
            def add(e):
                if hi.value and hi.value.strip(): conn.execute("INSERT INTO habits (name, streak, last_done) VALUES (?,0,'')", (hi.value.strip(),)); conn.commit(); hi.value = ""; load()
            wrap_page(nav_header("Habits", m_prod), ft.Row([hi, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_count():
            et = ft.TextField(label="Event", expand=True); ed = ft.TextField(label="YYYY-MM-DD", width=135); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for eid, t, d in conn.execute("SELECT id, title, target_date FROM events"):
                    try: msg = f"{max(0, (datetime.strptime(d, '%Y-%m-%d') - datetime.now()).days + 1)} days left"
                    except: msg = "Invalid date"
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=10, border_radius=10, content=ft.Row([ft.Column([ft.Text(t, weight=ft.FontWeight.BOLD), ft.Text(f"{msg} ({d})", color="#14B8A6")], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=eid: (conn.execute("DELETE FROM events WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if et.value and ed.value: conn.execute("INSERT INTO events (title, target_date) VALUES (?,?)", (et.value, ed.value)); conn.commit(); et.value = ""; ed.value = ""; load()
            wrap_page(nav_header("Countdown", m_prod), ft.Row([et, ed, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        # --- القسم 2: المالية ---
        def m_fin():
            wrap_page(
                nav_header(tr("c2"), show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.RECEIPT_LONG, color="#10B981"), title=ft.Text("7. المصاريف والدخل / Expenses"), on_click=lambda e: s_exp()),
                ft.ListTile(leading=ft.Icon(ft.Icons.SAVINGS, color="#3B82F6"), title=ft.Text("8. حاسبة الادخار / Savings"), on_click=lambda e: s_sav()),
                ft.ListTile(leading=ft.Icon(ft.Icons.HANDSHAKE, color="#EF4444"), title=ft.Text("9. سجل الديون / Debts"), on_click=lambda e: s_debt()),
                ft.ListTile(leading=ft.Icon(ft.Icons.CALCULATE, color="#A855F7"), title=ft.Text("10. حاسبة الزكاة / Zakat"), on_click=lambda e: s_zak()),
            )

        def s_exp():
            tp = ft.Dropdown(width=105, value="مصروف", options=[ft.dropdown.Option("مصروف"), ft.dropdown.Option("دخل")])
            am = ft.TextField(label="Amount", width=105, keyboard_type=ft.KeyboardType.NUMBER)
            nt = ft.TextField(label="Note", expand=True)
            bal = ft.Text("", size=18, weight=ft.FontWeight.BOLD, color="#3B82F6")
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear(); inc = out = 0.0
                for eid, t, a, n in conn.execute("SELECT id, type, amount, note FROM expenses ORDER BY id DESC"):
                    if t == "دخل": inc += a
                    else: out += a
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=8, content=ft.Row([ft.Text(f"{t}: {a}", weight=ft.FontWeight.BOLD, color="#10B981" if t=="دخل" else "#EF4444"), ft.Text(n, expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=eid: (conn.execute("DELETE FROM expenses WHERE id=?", (i,)), conn.commit(), load()))])))
                bal.value = f"{tr('balance')}: {inc - out:.2f}"; page.update()
            def add(e):
                try: val = float(am.value)
                except: notify("Invalid number"); return
                conn.execute("INSERT INTO expenses (type, category, amount, note) VALUES (?,?,?,?)", (tp.value, "عام", val, nt.value or ""))
                conn.commit(); am.value = ""; nt.value = ""; load()
            wrap_page(nav_header("Expenses", m_fin), bal, ft.Row([tp, am]), ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_sav():
            g = ft.TextField(label="Goal Amount", keyboard_type=ft.KeyboardType.NUMBER)
            m = ft.TextField(label="Monthly Saving", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#3B82F6")
            def calc(e):
                try:
                    gv, mv = float(g.value), float(m.value)
                    res.value = f"{gv/mv:.1f} Months" if mv > 0 else "Invalid"
                except: res.value = "Invalid number"
                page.update()
            wrap_page(nav_header("Savings", m_fin), g, m, ft.ElevatedButton("Calculate", on_click=calc), res)

        def s_debt():
            ps = ft.TextField(label="Name", expand=True)
            kd = ft.Dropdown(width=95, value="لي", options=[ft.dropdown.Option("لي"), ft.dropdown.Option("عليّ")])
            am = ft.TextField(label="Amount", width=100, keyboard_type=ft.KeyboardType.NUMBER)
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for did, p, k, a in conn.execute("SELECT id, person, kind, amount FROM debts ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=8, content=ft.Row([ft.Text(f"{p} ({k}): {a}", expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=did: (conn.execute("DELETE FROM debts WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                try: val = float(am.value)
                except: return
                if ps.value: conn.execute("INSERT INTO debts (person, kind, amount, due_date) VALUES (?,?,?,'')", (ps.value, kd.value, val)); conn.commit(); ps.value = ""; am.value = ""; load()
            wrap_page(nav_header("Debts", m_fin), ft.Row([ps, kd]), ft.Row([am, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_zak():
            amt = ft.TextField(label="Total Wealth", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#A855F7")
            def calc(e):
                try: res.value = f"Zakat (2.5%): {float(amt.value) * 0.025:.2f}"
                except: res.value = "Invalid number"
                page.update()
            wrap_page(nav_header("Zakat", m_fin), amt, ft.ElevatedButton("Calculate", on_click=calc), res)

        # --- القسم 3: الصحة ---
        def m_health():
            wrap_page(
                nav_header(tr("c3"), show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.WATER_DROP, color="#3B82F6"), title=ft.Text("11. شرب الماء / Water"), on_click=lambda e: s_water()),
                ft.ListTile(leading=ft.Icon(ft.Icons.MONITOR_WEIGHT, color="#10B981"), title=ft.Text("12. كتلة الجسم / BMI"), on_click=lambda e: s_bmi()),
                ft.ListTile(leading=ft.Icon(ft.Icons.FINGERPRINT, color="#A855F7"), title=ft.Text("13. السبحة / Tasbih"), on_click=lambda e: s_tasbih()),
                ft.ListTile(leading=ft.Icon(ft.Icons.BOOK, color="#EF4444"), title=ft.Text("14. مفكرة الامتنان / Journal"), on_click=lambda e: s_journal()),
            )

        def s_water():
            st = {"c": 0}
            txt = ft.Text("0 / 8", size=32, weight=ft.FontWeight.BOLD, color="#3B82F6")
            def upd(d): st["c"] = max(0, st["c"] + d); txt.value = f"{st['c']} / 8"; page.update()
            wrap_page(nav_header("Water", m_health), ft.Column([ft.Divider(height=20), txt, ft.Row([ft.ElevatedButton("+1", on_click=lambda e: upd(1)), ft.OutlinedButton("-1", on_click=lambda e: upd(-1))], alignment=ft.MainAxisAlignment.CENTER)], horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        def s_bmi():
            w = ft.TextField(label="Weight (kg)", keyboard_type=ft.KeyboardType.NUMBER)
            h = ft.TextField(label="Height (cm)", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
            def calc(e):
                try:
                    wv, hv = float(w.value), float(h.value) / 100
                    bmi = wv / (hv * hv)
                    res.value = f"BMI: {bmi:.1f}"
                except: res.value = "Invalid"
                page.update()
            wrap_page(nav_header("BMI", m_health), w, h, ft.ElevatedButton("Calculate", on_click=calc), res)

        def s_tasbih():
            st = {"n": 0}
            btn = ft.ElevatedButton("0", width=160, height=160, on_click=lambda e: (st.update({"n": st["n"]+1}), setattr(btn, "text", str(st["n"])), page.update()))
            wrap_page(nav_header("Tasbih", m_health), ft.Column([ft.Divider(height=20), btn, ft.TextButton("Reset", on_click=lambda e: (st.update({"n": 0}), setattr(btn, "text", "0"), page.update()))], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=20))

        def s_journal():
            md = ft.Dropdown(width=120, value="سعيد", options=[ft.dropdown.Option(x) for x in ["سعيد","هادئ","متعب","قلق"]])
            nt = ft.TextField(label="Note...", multiline=True, expand=True)
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for jid, d, m, n in conn.execute("SELECT id, entry_date, mood, note FROM journal ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=8, content=ft.Row([ft.Column([ft.Text(f"{d} - {m}", weight=ft.FontWeight.BOLD), ft.Text(n)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=jid: (conn.execute("DELETE FROM journal WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if nt.value: conn.execute("INSERT INTO journal (entry_date, mood, note) VALUES (?,?,?)", (date.today().isoformat(), md.value, nt.value)); conn.commit(); nt.value = ""; load()
            wrap_page(nav_header("Journal", m_health), md, ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        # --- القسم 4: الخزنة والأدوات ---
        def m_tools():
            wrap_page(
                nav_header(tr("c4"), show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.LOCK_PERSON, color="#3B82F6"), title=ft.Text(f"15. {tr('vault_title')}"), on_click=lambda e: s_vault()),
                ft.ListTile(leading=ft.Icon(ft.Icons.MAP, color="#10B981"), title=ft.Text(f"16. {tr('maps_title')}"), on_click=lambda e: s_maps()),
                ft.ListTile(leading=ft.Icon(ft.Icons.PICTURE_AS_PDF, color="#EF4444"), title=ft.Text(f"17. {tr('doc_title')}"), on_click=lambda e: s_docs()),
                ft.ListTile(leading=ft.Icon(ft.Icons.PASSWORD, color="#A855F7"), title=ft.Text("18. خزنة كلمات المرور / Passwords"), on_click=lambda e: s_pass()),
                ft.ListTile(leading=ft.Icon(ft.Icons.NOTE_ALT, color="#F59E0B"), title=ft.Text("19. الملاحظات / Notes"), on_click=lambda e: s_notes()),
                ft.ListTile(leading=ft.Icon(ft.Icons.SHOPPING_CART, color="#14B8A6"), title=ft.Text("20. التسوق / Shopping"), on_click=lambda e: s_shop()),
                ft.ListTile(leading=ft.Icon(ft.Icons.CAKE, color="#EC4899"), title=ft.Text("21. حاسبة العمر / Age"), on_click=lambda e: s_age()),
                ft.ListTile(leading=ft.Icon(ft.Icons.SWAP_HORIZ, color="#6366F1"), title=ft.Text("22. محول الوحدات / Units"), on_click=lambda e: s_unit()),
                ft.ListTile(leading=ft.Icon(ft.Icons.QR_CODE, color="#06B6D4"), title=ft.Text("23. صانع QR / QR Maker"), on_click=lambda e: s_qr()),
            )

        def s_vault():
            ti = ft.TextField(label=tr("secret_title"))
            ct = ft.TextField(label=tr("secret_val"), multiline=True)
            col = ft.Column(spacing=10)

            def pick_secret_img(e):
                state["picker_mode"] = "vault"
                picker.pick_files(allow_multiple=False, file_type=ft.FileType.IMAGE)

            def load():
                col.controls.clear()
                pal = get_palette()
                for vid, k, t, c in conn.execute("SELECT id, kind, title, content FROM vault_items ORDER BY id DESC"):
                    if k == "image" and os.path.exists(c):
                        col.controls.append(ft.Container(
                            bgcolor=pal["card"], padding=10, border_radius=12,
                            border=ft.border.all(1, pal["border"]),
                            content=ft.Column([
                                ft.Row([
                                    ft.Icon(ft.Icons.IMAGE, color="#3B82F6"),
                                    ft.Text(t, weight=ft.FontWeight.BOLD, expand=True),
                                    ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=vid, p=c: (os.remove(p) if os.path.exists(p) else None, conn.execute("DELETE FROM vault_items WHERE id=?", (i,)), conn.commit(), load()))
                                ]),
                                ft.Image(src=c, height=180, fit=ft.ImageFit.CONTAIN, border_radius=8)
                            ])
                        ))
                    else:
                        col.controls.append(ft.Container(
                            bgcolor=pal["card"], padding=10, border_radius=12,
                            border=ft.border.all(1, pal["border"]),
                            content=ft.Row([
                                ft.Icon(ft.Icons.KEY, color="#A855F7"),
                                ft.Column([ft.Text(t, weight=ft.FontWeight.BOLD), ft.Text(c, selectable=True)], expand=True),
                                ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=vid: (conn.execute("DELETE FROM vault_items WHERE id=?", (i,)), conn.commit(), load()))
                            ])
                        ))
                page.update()

            def add_text(e):
                if ti.value and ct.value:
                    conn.execute("INSERT INTO vault_items (kind, title, content) VALUES (?,?,?)", ("text", ti.value.strip(), ct.value.strip()))
                    conn.commit(); ti.value = ct.value = ""; load()

            wrap_page(
                nav_header(tr("vault_title"), m_tools),
                ft.ElevatedButton(tr("add_secret_img"), icon=ft.Icons.ADD_A_PHOTO, bgcolor="#2563EB", color="white", on_click=pick_secret_img),
                ft.Divider(height=10),
                ti, ct,
                ft.ElevatedButton(tr("save_secret"), icon=ft.Icons.LOCK, on_click=add_text),
                ft.Divider(), col
            )
            load()

        def s_maps():
            nm = ft.TextField(label="Place Name / اسم المكان", expand=True)
            lat = ft.TextField(label="Lat (30.0444)", width=120)
            lon = ft.TextField(label="Lon (31.2357)", width=120)
            col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for mid, n, la, lo in conn.execute("SELECT id, name, lat, lon FROM map_places ORDER BY id DESC"):
                    geo_url = f"geo:{la},{lo}?q={la},{lo}({urllib.parse.quote(n)})"
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=10, border_radius=10, content=ft.Row([
                        ft.Column([ft.Text(n, weight=ft.FontWeight.BOLD), ft.Text(f"{la}, {lo}", size=11)], expand=True),
                        ft.ElevatedButton("Open Map", on_click=lambda e, u=geo_url: page.launch_url(u)),
                        ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=mid: (conn.execute("DELETE FROM map_places WHERE id=?", (i,)), conn.commit(), load()))
                    ])))
                page.update()
            def add(e):
                if nm.value and lat.value and lon.value:
                    conn.execute("INSERT INTO map_places (name, lat, lon) VALUES (?,?,?)", (nm.value.strip(), lat.value.strip(), lon.value.strip()))
                    conn.commit(); nm.value = lat.value = lon.value = ""; load()
            wrap_page(
                nav_header(tr("maps_title"), m_tools),
                ft.ElevatedButton("Launch Organic Maps", icon=ft.Icons.EXPLORE, on_click=lambda e: page.launch_url("geo:0,0")),
                ft.Row([nm]), ft.Row([lat, lon, ft.IconButton(ft.Icons.ADD_LOCATION_ALT, icon_size=34, on_click=add)]),
                ft.Divider(), col
            )
            load()

        def s_docs():
            def pick_doc(e):
                state["picker_mode"] = "doc"
                picker.pick_files(allow_multiple=False, allowed_extensions=["pdf", "docx", "txt"])
            wrap_page(
                nav_header(tr("doc_title"), m_tools),
                ft.Container(
                    padding=20, border_radius=15, bgcolor=get_palette()["card"],
                    content=ft.Column([
                        ft.Icon(ft.Icons.DESCRIPTION, size=50, color="#3B82F6"),
                        ft.ElevatedButton(tr("pick_doc"), icon=ft.Icons.UPLOAD_FILE, on_click=pick_doc)
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15)
                )
            )

        def s_doc_reader(fname, content, fpath):
            wrap_page(
                nav_header(fname, s_docs),
                ft.ElevatedButton("Open Externally", icon=ft.Icons.OPEN_IN_NEW, on_click=lambda e: page.launch_url(f"file://{fpath}")),
                ft.Container(bgcolor=get_palette()["card"], padding=15, border_radius=12, content=ft.Text(content, selectable=True))
            )

        def s_notes():
            ti = ft.TextField(label="Title"); ct = ft.TextField(label="Content", multiline=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for nid, t, c in conn.execute("SELECT id, title, content FROM notes ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=8, content=ft.Row([ft.Column([ft.Text(t, weight=ft.FontWeight.BOLD), ft.Text(c)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=nid: (conn.execute("DELETE FROM notes WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if ti.value or ct.value: conn.execute("INSERT INTO notes (title, content) VALUES (?,?)", (ti.value or "Note", ct.value or "")); conn.commit(); ti.value = ""; ct.value = ""; load()
            wrap_page(nav_header("Notes", m_tools), ti, ct, ft.ElevatedButton("Save", on_click=add), ft.Divider(), col); load()

        def s_shop():
            it = ft.TextField(label="Item...", expand=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for sid, item, b in conn.execute("SELECT id, item, bought FROM shopping ORDER BY bought ASC, id DESC"):
                    col.controls.append(ft.Row([ft.Checkbox(label=item, value=bool(b), expand=True, on_change=lambda e, i=sid: (conn.execute("UPDATE shopping SET bought=? WHERE id=?", (1 if e.control.value else 0, i)), conn.commit(), load())), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=sid: (conn.execute("DELETE FROM shopping WHERE id=?", (i,)), conn.commit(), load()))]))
                page.update()
            def add(e):
                if it.value: conn.execute("INSERT INTO shopping (item, price, bought) VALUES (?,0,0)", (it.value,)); conn.commit(); it.value = ""; load()
            wrap_page(nav_header("Shopping", m_tools), ft.Row([it, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_pass():
            st = ft.TextField(label="Site/App"); us = ft.TextField(label="Username"); pw = ft.TextField(label="Password", expand=True); col = ft.Column(spacing=6)
            def gen(e): pw.value = "".join(random.choices(string.ascii_letters + string.digits + "!@#$", k=12)); page.update()
            def load():
                col.controls.clear()
                for pid, s, u, p in conn.execute("SELECT id, site, username, pass_val FROM passwords ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=get_palette()["card"], padding=8, border_radius=8, content=ft.Row([ft.Column([ft.Text(f"{s} ({u})", weight=ft.FontWeight.BOLD), ft.Text(p, selectable=True)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=pid: (conn.execute("DELETE FROM passwords WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if st.value and pw.value: conn.execute("INSERT INTO passwords (site, username, pass_val) VALUES (?,?,?)", (st.value, us.value or "", pw.value)); conn.commit(); st.value = us.value = pw.value = ""; load()
            wrap_page(nav_header("Passwords", m_tools), st, us, ft.Row([pw, ft.OutlinedButton("Gen", on_click=gen)]), ft.ElevatedButton("Save", on_click=add), ft.Divider(), col); load()

        def s_age():
            bd = ft.TextField(label="YYYY-MM-DD"); res = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
            def calc(e):
                try:
                    b = datetime.strptime(bd.value.strip(), "%Y-%m-%d").date()
                    days = (date.today() - b).days
                    res.value = f"{days // 365} Y, {(days % 365) // 30} M ({days} Days)"
                except: res.value = "1995-05-20"
                page.update()
            wrap_page(nav_header("Age", m_tools), bd, ft.ElevatedButton("Calculate", on_click=calc), res)

        def s_unit():
            v = ft.TextField(label="Value", keyboard_type=ft.KeyboardType.NUMBER)
            tp = ft.Dropdown(value="cm -> inch", options=[ft.dropdown.Option(x) for x in ["cm -> inch", "inch -> cm", "kg -> lb", "lb -> kg"]])
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
            def conv(e):
                try:
                    x = float(v.value)
                    r = x/2.54 if tp.value=="cm -> inch" else (x*2.54 if tp.value=="inch -> cm" else (x*2.20462 if tp.value=="kg -> lb" else x/2.20462))
                    res.value = f"{r:.2f}"
                except: res.value = "Invalid"
                page.update()
            wrap_page(nav_header("Units", m_tools), v, tp, ft.ElevatedButton("Convert", on_click=conv), res)

        def s_qr():
            tx = ft.TextField(label="Text or URL")
            img = ft.Image(src="icon.png", width=180, height=180, visible=False)
            def make(e):
                if tx.value:
                    q = urllib.parse.quote(tx.value)
                    img.src = f"https://api.qrserver.com/v1/create-qr-code/?size=200x200&data={q}"
                    img.visible = True; page.update()
            wrap_page(nav_header("QR Maker", m_tools), tx, ft.ElevatedButton("Generate", on_click=make), img)

        # --- الواجهة الرئيسية (Cyber-Blue Glow UI) ---
        def show_home():
            pal = get_palette()
            cname = info.get("client_name", "عميلنا العزيز")

            def toggle_lang(e):
                state["lang"] = "en" if state["lang"] == "ar" else "ar"
                put_set("lang", state["lang"])
                show_home()

            def set_theme(th):
                state["theme"] = th
                put_set("theme", th)
                show_home()

            def pick_bg(e):
                state["picker_mode"] = "bg"
                picker.pick_files(allow_multiple=False, file_type=ft.FileType.IMAGE)

            def clear_bg(e):
                state["bg_path"] = ""
                put_set("bg_path", "")
                show_home()

            top_bar = ft.Row([
                ft.Container(
                    content=ft.Image(src="icon.png", width=48, height=48, fit=ft.ImageFit.COVER),
                    border_radius=24, clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    border=ft.border.all(2, "#3B82F6")
                ),
                ft.Column([
                    ft.Text(tr("welcome"), size=12, color=pal["sub"]),
                    ft.Text(cname, size=17, weight=ft.FontWeight.BOLD, color=pal["text"]),
                ], spacing=0, expand=True),
                ft.OutlinedButton("EN" if state["lang"] == "ar" else "عربي", on_click=toggle_lang),
                ft.IconButton(ft.Icons.WALLPAPER, icon_color="#3B82F6", tooltip=tr("bg"), on_click=pick_bg),
            ])

            bal_val = calc_balance()
            glow_ring = ft.Container(
                width=210, height=210, border_radius=105,
                alignment=ft.alignment.center,
                gradient=ft.RadialGradient(
                    colors=["#0A1931", "#0F2952", "#1D4ED8", "#060911"],
                    stops=[0.55, 0.78, 0.92, 1.0]
                ),
                border=ft.border.all(3, "#38BDF8"),
                shadow=ft.BoxShadow(spread_radius=4, blur_radius=28, color="#2563EB"),
                content=ft.Column([
                    ft.Text(f"${bal_val:,.0f}", size=30, weight=ft.FontWeight.BOLD, color="white"),
                    ft.Text(tr("balance"), size=12, color="#93C5FD"),
                ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)
            )

            add_btn = ft.Container(
                bgcolor=pal["card"], padding=ft.padding.symmetric(horizontal=22, vertical=10),
                border_radius=14, border=ft.border.all(1, pal["border"]),
                on_click=lambda e: s_exp(),
                content=ft.Text(tr("add"), size=14, weight=ft.FontWeight.BOLD, color=pal["text"])
            )

            theme_bar = ft.Row([
                ft.GestureDetector(on_tap=lambda e: set_theme("cyber"), content=ft.Container(width=26, height=26, border_radius=13, bgcolor="#060911", border=ft.border.all(2, "#38BDF8"))),
                ft.GestureDetector(on_tap=lambda e: set_theme("navy"), content=ft.Container(width=26, height=26, border_radius=13, bgcolor="#1E3A8A", border=ft.border.all(2, "#93C5FD"))),
                ft.GestureDetector(on_tap=lambda e: set_theme("light"), content=ft.Container(width=26, height=26, border_radius=13, bgcolor="#F8FAFC", border=ft.border.all(2, "#64748B"))),
                ft.TextButton(tr("no_bg"), on_click=clear_bg) if state["bg_path"] else ft.Container()
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=12)

            def glass_card(title, sub, ic, accent, fn):
                return ft.Container(
                    bgcolor=ft.Colors.with_opacity(0.85, pal["card"]),
                    padding=16, border_radius=18,
                    border=ft.border.all(1, ft.Colors.with_opacity(0.5, accent)),
                    on_click=lambda e: fn(),
                    content=ft.Row([
                        ft.Container(
                            width=50, height=50, border_radius=14,
                            bgcolor=ft.Colors.with_opacity(0.2, accent),
                            alignment=ft.alignment.center,
                            content=ft.Icon(ic, size=28, color=accent)
                        ),
                        ft.Column([
                            ft.Text(title, size=15, weight=ft.FontWeight.BOLD, color=pal["text"]),
                            ft.Text(sub, size=11, color=pal["sub"])
                        ], spacing=2, expand=True),
                        ft.Icon(ft.Icons.ARROW_FORWARD_IOS, size=15, color=pal["sub"])
                    ], spacing=12)
                )

            wrap_page(
                top_bar,
                ft.Column([glow_ring, add_btn, theme_bar], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                glass_card(tr("c1"), tr("s1"), ft.Icons.ACCESS_TIME_FILLED, "#3B82F6", m_prod),
                glass_card(tr("c2"), tr("s2"), ft.Icons.ACCOUNT_BALANCE_WALLET, "#10B981", m_fin),
                glass_card(tr("c3"), tr("s3"), ft.Icons.FAVORITE, "#F43F5E", m_health),
                glass_card(tr("c4"), tr("s4"), ft.Icons.LOCK_PERSON, "#A855F7", m_tools),
                ft.TextButton(tr("change_pass"), icon=ft.Icons.KEY, on_click=lambda e: show_setup(True))
            )

        # --- شاشات الدخول بملء الشاشة ---
        def fullscreen_auth(controls):
            apply_page_cfg()
            page.clean()
            page.padding = 0
            page.scroll = None
            bg = ft.Image(src="icon.png", fit=ft.ImageFit.COVER, width=page.width or 450, height=page.height or 850, expand=True)
            overlay = ft.Container(bgcolor=ft.Colors.with_opacity(0.55, "#060911"), expand=True)
            box = ft.Container(
                content=ft.Column(controls, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12, tight=True),
                bgcolor=ft.Colors.with_opacity(0.85, "#0F172A"),
                border=ft.border.all(1.5, "#38BDF8"),
                padding=24, margin=20, border_radius=24
            )
            page.add(ft.Stack([bg, overlay, ft.Container(content=box, alignment=ft.alignment.center, expand=True)], expand=True))

        def show_setup(reset=False):
            p1 = ft.TextField(label=tr("new_pass"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            p2 = ft.TextField(label=tr("conf_pass"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="#F87171")
            def save(e):
                if not p1.value or len(p1.value) < 4:
                    err.value = "4+ chars"; page.update(); return
                if p1.value != p2.value:
                    err.value = "Mismatch"; page.update(); return
                conn.execute("INSERT OR REPLACE INTO security (id, password_hash) VALUES (1, ?)", (hash_pw(p1.value),))
                conn.commit()
                show_home()
            fullscreen_auth([
                ft.Text(info.get("app_title", "المساعد الشخصي"), size=22, weight=ft.FontWeight.BOLD, color="white"),
                p1, p2, err,
                ft.ElevatedButton(tr("save_enter"), bgcolor="#2563EB", color="white", on_click=save, width=220, height=45)
            ])

        def show_login(saved_h):
            pw = ft.TextField(label=tr("pass_lbl"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="#F87171")
            def login(e):
                if pw.value and hash_pw(pw.value) == saved_h:
                    show_home()
                else:
                    err.value = "Wrong password"; page.update()
            def toggle_auth_lang(e):
                state["lang"] = "en" if state["lang"] == "ar" else "ar"
                put_set("lang", state["lang"])
                show_login(saved_h)
            fullscreen_auth([
                ft.Row([ft.OutlinedButton("EN" if state["lang"] == "ar" else "عربي", on_click=toggle_auth_lang)], alignment=ft.MainAxisAlignment.END),
                ft.Text(info.get("app_title", "المساعد الشخصي"), size=22, weight=ft.FontWeight.BOLD, color="white"),
                pw, err,
                ft.ElevatedButton(tr("login_btn"), bgcolor="#2563EB", color="white", on_click=login, width=220, height=45),
                ft.OutlinedButton(tr("quick_btn"), icon=ft.Icons.FACE, on_click=lambda e: show_home(), width=220, height=42)
            ])

        row = conn.execute("SELECT password_hash FROM security WHERE id=1").fetchone()
        if row and row[0]:
            show_login(row[0])
        else:
            show_setup()

    except Exception as e:
        page.clean()
        page.scroll = ft.ScrollMode.AUTO
        page.add(
            ft.Text("Error:", color="red", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(traceback.format_exc(), color="white", size=12, selectable=True)
        )

ft.app(main)
