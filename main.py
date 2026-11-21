import flet as ft
import json, sqlite3, hashlib, os, traceback, asyncio, random, string, shutil
from datetime import datetime, date

def get_storage_dir():
    storage = os.getenv("FLET_APP_STORAGE_DATA")
    if storage and os.path.exists(storage):
        return storage
    base = os.path.dirname(os.path.abspath(__file__))
    return base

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
        "CREATE TABLE IF NOT EXISTS passwords (id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT, username TEXT, pass_val TEXT)"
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

def get_setting(conn, key, default=""):
    row = conn.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
    return row[0] if row else default

def set_setting(conn, key, val):
    conn.execute("INSERT OR REPLACE INTO settings (k, v) VALUES (?, ?)", (key, str(val)))
    conn.commit()

TR = {
    "ar": {
        "welcome": "أهلاً بك،",
        "subtitle": "مساعدك الشخصي المتكامل",
        "balance": "الرصيد الصافي",
        "bg_btn": "تغيير الخلفية",
        "bg_clear": "إزالة الخلفية",
        "theme_btn": "الثيم",
        "lang_btn": "EN",
        "cat1": "إدارة الوقت والمهام",
        "cat1_sub": "المهام، بومودورو، الجدول، الأدوية، العادات، العد التنازلي",
        "cat2": "الإدارة المالية والشخصية",
        "cat2_sub": "المصاريف، الادخار، الديون، حاسبة الزكاة",
        "cat3": "الصحة ونمط الحياة",
        "cat3_sub": "شرب الماء، BMI، السبحة، مفكرة الامتنان",
        "cat4": "الأدوات السريعة والملفات",
        "cat4_sub": "الملاحظات، التسوق، كلمات المرور، العمر، الوحدات، قارئ الملفات",
        "change_pw": "تغيير كلمة السر",
        "setup_title": "تعيين كلمة سر",
        "new_pw": "كلمة السر الجديدة",
        "conf_pw": "تأكيد كلمة السر",
        "save_enter": "حفظ ودخول",
        "pw_label": "كلمة السر",
        "unlock_btn": "فتح التطبيق",
        "pw_short": "4 أحرف/أرقام على الأقل",
        "pw_mismatch": "كلمتا السر غير متطابقتين",
        "pw_wrong": "كلمة السر غير صحيحة",
        "bg_updated": "تم تحديث الخلفية بنجاح",
        "bg_removed": "تمت إزالة الخلفية",
        "bg_err": "تعذر تحميل الصورة، اختر صورة أصغر",
        "t1": "1. قائمة المهام والأولويات",
        "t2": "2. مؤقت بومودورو (25/5)",
        "t3": "3. الجدول الأسبوعي",
        "t4": "4. تذكير الأدوية والمواعيد",
        "t5": "5. متتبع العادات اليومية",
        "t6": "6. العد التنازلي للمناسبات",
        "t7": "7. متتبع المصاريف والدخل",
        "t8": "8. حاسبة هدف الادخار",
        "t9": "9. سجل الديون والأقساط",
        "t10": "10. حاسبة الزكاة والميزانية",
        "t11": "11. متتبع شرب الماء",
        "t12": "12. حاسبة كتلة الجسم BMI",
        "t13": "13. السبحة الإلكترونية",
        "t14": "14. مفكرة الامتنان والمزاج",
        "t15": "15. الملاحظات السريعة",
        "t16": "16. قائمة التسوق",
        "t17": "17. خزنة كلمات المرور ومولدها",
        "t18": "18. حاسبة العمر الدقيقة",
        "t19": "19. محول الوحدات (طول/وزن)",
        "t20": "20. قارئ ملفات PDF و Word"
    },
    "en": {
        "welcome": "Welcome back,",
        "subtitle": "Your All-in-One Personal Assistant",
        "balance": "Net Balance",
        "bg_btn": "Wallpaper",
        "bg_clear": "Clear BG",
        "theme_btn": "Theme",
        "lang_btn": "عربي",
        "cat1": "Time & Task Management",
        "cat1_sub": "Tasks, Pomodoro, Schedule, Meds, Habits, Countdown",
        "cat2": "Finance & Budget",
        "cat2_sub": "Expenses, Savings, Debts, Zakat Calculator",
        "cat3": "Health & Lifestyle",
        "cat3_sub": "Water Tracker, BMI, Tasbih, Gratitude Journal",
        "cat4": "Quick Tools & Docs",
        "cat4_sub": "Notes, Shopping, Passwords, Age, Units, PDF/Word Reader",
        "change_pw": "Change Password",
        "setup_title": "Set Password",
        "new_pw": "New Password",
        "conf_pw": "Confirm Password",
        "save_enter": "Save & Enter",
        "pw_label": "Password",
        "unlock_btn": "Unlock App",
        "pw_short": "Minimum 4 characters",
        "pw_mismatch": "Passwords do not match",
        "pw_wrong": "Incorrect password",
        "bg_updated": "Wallpaper updated successfully",
        "bg_removed": "Wallpaper removed",
        "bg_err": "Failed to load image, pick a smaller one",
        "t1": "1. Tasks & Priorities",
        "t2": "2. Pomodoro Timer (25/5)",
        "t3": "3. Weekly Schedule",
        "t4": "4. Medication & Reminders",
        "t5": "5. Daily Habit Tracker",
        "t6": "6. Event Countdown",
        "t7": "7. Income & Expense Tracker",
        "t8": "8. Savings Goal Calculator",
        "t9": "9. Debts & Installments",
        "t10": "10. Zakat & Budget Calculator",
        "t11": "11. Water Intake Tracker",
        "t12": "12. BMI Calculator",
        "t13": "13. Digital Tasbih",
        "t14": "14. Gratitude & Mood Journal",
        "t15": "15. Quick Notes",
        "t16": "16. Shopping List",
        "t17": "17. Password Vault & Generator",
        "t18": "18. Exact Age Calculator",
        "t19": "19. Unit Converter",
        "t20": "20. PDF & Word Reader"
    }
}

def main(page: ft.Page):
    try:
        conn = init_db()
        info = load_info()
        state = {
            "lang": get_setting(conn, "lang", "ar"),
            "theme": get_setting(conn, "theme", "cyber"),
            "bg": get_setting(conn, "bg_path", ""),
            "view": "home"
        }

        def t(k):
            return TR.get(state["lang"], TR["ar"]).get(k, k)

        def apply_page_props():
            page.title = info.get("app_title", "المساعد الشخصي")
            page.rtl = (state["lang"] == "ar")
            page.theme_mode = ft.ThemeMode.LIGHT if state["theme"] == "light" else ft.ThemeMode.DARK

        apply_page_props()

        def notify(msg):
            page.open(ft.SnackBar(ft.Text(msg)))

        # --- Safe Wallpaper Picker ---
        def on_bg_picked(e: ft.FilePickerResultEvent):
            try:
                if e.files and len(e.files) > 0:
                    f = e.files[0]
                    src_path = getattr(f, "path", None)
                    if src_path and os.path.exists(src_path):
                        size_mb = os.path.getsize(src_path) / (1024 * 1024)
                        if size_mb > 8.0:
                            notify(t("bg_err"))
                            return
                        ext = os.path.splitext(src_path)[1] or ".jpg"
                        dest_path = os.path.join(get_storage_dir(), f"custom_bg_{int(datetime.now().timestamp())}{ext}")
                        shutil.copyfile(src_path, dest_path)
                        old_bg = state["bg"]
                        if old_bg and os.path.exists(old_bg) and "custom_bg_" in old_bg:
                            try:
                                os.remove(old_bg)
                            except:
                                pass
                        state["bg"] = dest_path
                        set_setting(conn, "bg_path", dest_path)
                        notify(t("bg_updated"))
                        if state["view"] == "home":
                            show_home()
                    else:
                        notify(t("bg_err"))
            except Exception:
                notify(t("bg_err"))

        bg_picker = ft.FilePicker(on_result=on_bg_picked)

        def open_bg_picker(e):
            if bg_picker not in page.overlay:
                page.overlay.append(bg_picker)
                page.update()
            bg_picker.pick_files(allow_multiple=False, allowed_extensions=["png", "jpg", "jpeg", "webp"])

        def clear_bg(e=None):
            old_bg = state["bg"]
            if old_bg and os.path.exists(old_bg) and "custom_bg_" in old_bg:
                try:
                    os.remove(old_bg)
                except:
                    pass
            state["bg"] = ""
            set_setting(conn, "bg_path", "")
            notify(t("bg_removed"))
            if state["view"] == "home":
                show_home()

        def toggle_lang(e=None):
            state["lang"] = "en" if state["lang"] == "ar" else "ar"
            set_setting(conn, "lang", state["lang"])
            apply_page_props()
            if state["view"] == "home":
                show_home()
            elif state["view"] == "login":
                row = conn.execute("SELECT password_hash FROM security WHERE id=1").fetchone()
                if row:
                    show_login(row[0])
            elif state["view"] == "setup":
                show_setup()

        def cycle_theme(e=None):
            order = ["cyber", "navy", "light"]
            idx = (order.index(state["theme"]) + 1) % len(order) if state["theme"] in order else 0
            state["theme"] = order[idx]
            set_setting(conn, "theme", state["theme"])
            apply_page_props()
            if state["view"] == "home":
                show_home()

        def palette():
            if state["theme"] == "light":
                return {
                    "bg": "#F2F5FA",
                    "card": "#FFFFFF",
                    "border": "#D0D9E8",
                    "text": "#0F172A",
                    "sub": "#475569",
                    "accent": "#2563EB",
                    "glow": "#93C5FD"
                }
            elif state["theme"] == "navy":
                return {
                    "bg": "#081226",
                    "card": "#101E38",
                    "border": "#1E3A6E",
                    "text": "#F8FAFC",
                    "sub": "#94A3B8",
                    "accent": "#38BDF8",
                    "glow": "#0284C7"
                }
            else:
                return {
                    "bg": "#060911",
                    "card": "#0E1424",
                    "border": "#1D355E",
                    "text": "#FFFFFF",
                    "sub": "#94A3B8",
                    "accent": "#2979FF",
                    "glow": "#00B0FF"
                }

        def render_screen(content_controls, scrollable=True):
            p = palette()
            page.clean()
            page.padding = 0
            page.bgcolor = p["bg"]

            inner = ft.Container(
                content=ft.Column(content_controls, spacing=12, scroll=ft.ScrollMode.AUTO if scrollable else None),
                padding=16,
                expand=True
            )

            if state["bg"] and os.path.exists(state["bg"]):
                bg_img = ft.Image(
                    src=state["bg"],
                    fit=ft.ImageFit.COVER,
                    filter_quality=ft.FilterQuality.LOW,
                    opacity=0.25,
                    width=450,
                    height=900,
                    error_content=ft.Container(bgcolor=p["bg"])
                )
                page.add(ft.Stack([bg_img, inner], expand=True))
            else:
                page.add(inner)
            page.update()

        def nav_header(title, back_fn):
            p = palette()
            return ft.Row([
                ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_color=p["text"], on_click=lambda e: back_fn()),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=p["text"], expand=True)
            ])

        def wrap_page(*controls):
            state["view"] = "sub"
            render_screen(list(controls), scrollable=True)

        # --- Section 1: Productivity ---
        def m_prod():
            p = palette()
            def tile(title, ic, col_ic, fn):
                return ft.Container(
                    bgcolor=p["card"], border=ft.border.all(1, p["border"]), border_radius=14, padding=6,
                    on_click=lambda e: fn(),
                    content=ft.ListTile(leading=ft.Icon(ic, color=col_ic), title=ft.Text(title, color=p["text"], weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=p["sub"]))
                )
            wrap_page(
                nav_header(t("cat1"), show_home),
                tile(t("t1"), ft.Icons.CHECK_CIRCLE, "#38BDF8", s_todo),
                tile(t("t2"), ft.Icons.TIMER, "#F43F5E", s_pomo),
                tile(t("t3"), ft.Icons.CALENDAR_MONTH, "#10B981", s_sched),
                tile(t("t4"), ft.Icons.NOTIFICATIONS_ACTIVE, "#F59E0B", s_rem),
                tile(t("t5"), ft.Icons.LOCAL_FIRE_DEPARTMENT, "#A855F7", s_habit),
                tile(t("t6"), ft.Icons.HOURGLASS_BOTTOM, "#14B8A6", s_count),
            )

        def s_todo():
            p = palette()
            t_in = ft.TextField(label="المهمة / Task...", expand=True)
            p_dd = ft.Dropdown(width=110, value="عاجل", options=[ft.dropdown.Option(x) for x in ["عاجل", "متوسط", "عادي"]])
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for tid, title, prio, done in conn.execute("SELECT id, title, priority, done FROM tasks WHERE reminder_time IS NULL ORDER BY done ASC, id DESC"):
                    c = "#EF4444" if prio=="عاجل" else ("#F59E0B" if prio=="متوسط" else "#10B981")
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=8, border_radius=10, content=ft.Row([
                        ft.Checkbox(value=bool(done), on_change=lambda e, i=tid: (conn.execute("UPDATE tasks SET done=? WHERE id=?", (1 if e.control.value else 0, i)), conn.commit(), load())),
                        ft.Text(title, color=p["text"], expand=True),
                        ft.Container(ft.Text(prio, color="white", size=11), bgcolor=c, padding=4, border_radius=6),
                        ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=tid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))
                    ])))
                page.update()
            def add(e):
                if t_in.value and t_in.value.strip():
                    conn.execute("INSERT INTO tasks (title, priority) VALUES (?,?)", (t_in.value.strip(), p_dd.value))
                    conn.commit(); t_in.value = ""; load()
            wrap_page(nav_header(t("t1"), m_prod), ft.Row([t_in, p_dd, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        def s_pomo():
            p = palette()
            st = {"sec": 1500, "run": False}
            txt = ft.Text("25:00", size=52, weight=ft.FontWeight.BOLD, color=p["glow"])
            async def tick():
                while st["run"] and st["sec"] > 0:
                    await asyncio.sleep(1)
                    if not st["run"]: break
                    st["sec"] -= 1; m, s = divmod(st["sec"], 60); txt.value = f"{m:02d}:{s:02d}"; page.update()
                if st["sec"] == 0 and st["run"]: st["run"] = False; notify("Time is up! / انتهى الوقت!")
            wrap_page(nav_header(t("t2"), lambda: (st.update({"run": False}), m_prod())), ft.Column([
                ft.Divider(height=20, color="transparent"), txt,
                ft.Row([ft.ElevatedButton("Start / بدء", on_click=lambda e: (st.update({"run": True}), page.run_task(tick)) if not st["run"] else None), ft.ElevatedButton("Stop / إيقاف", on_click=lambda e: st.update({"run": False}))], alignment=ft.MainAxisAlignment.CENTER),
                ft.Row([ft.OutlinedButton("25m", on_click=lambda e: (st.update({"run": False, "sec": 1500}), setattr(txt, "value", "25:00"), page.update())), ft.OutlinedButton("5m", on_click=lambda e: (st.update({"run": False, "sec": 300}), setattr(txt, "value", "05:00"), page.update()))], alignment=ft.MainAxisAlignment.CENTER)
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=16))

        def s_sched():
            p = palette()
            d_dd = ft.Dropdown(width=125, value="السبت", options=[ft.dropdown.Option(d) for d in ["السبت","الأحد","الاثنين","الثلاثاء","الأربعاء","الخميس","الجمعة"]])
            tm = ft.TextField(label="الوقت / Time", width=115); ac = ft.TextField(label="النشاط / Activity", expand=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for sid, d, tm_v, a in conn.execute("SELECT id, day, time_slot, activity FROM schedule ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=10, content=ft.Row([ft.Text(f"{d} ({tm_v})", color=p["glow"], weight=ft.FontWeight.BOLD), ft.Text(a, color=p["text"], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=sid: (conn.execute("DELETE FROM schedule WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if ac.value and ac.value.strip(): conn.execute("INSERT INTO schedule (day, time_slot, activity) VALUES (?,?,?)", (d_dd.value, tm.value or "", ac.value)); conn.commit(); ac.value = ""; load()
            wrap_page(nav_header(t("t3"), m_prod), ft.Row([d_dd, tm]), ft.Row([ac, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        def s_rem():
            p = palette()
            rt = ft.TextField(label="الدواء/الموعد / Reminder", expand=True); rh = ft.TextField(label="الساعة / Time", width=115); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for rid, title, h in conn.execute("SELECT id, title, reminder_time FROM tasks WHERE reminder_time IS NOT NULL ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=10, content=ft.Row([ft.Icon(ft.Icons.ALARM, color="#F59E0B"), ft.Text(f"{title} - {h}", color=p["text"], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=rid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if rt.value and rt.value.strip(): conn.execute("INSERT INTO tasks (title, priority, reminder_time) VALUES (?,'عاجل',?)", (rt.value, rh.value or "")); conn.commit(); rt.value = ""; rh.value = ""; notify("Saved / تم الحفظ"); load()
            wrap_page(nav_header(t("t4"), m_prod), ft.Row([rt, rh, ft.IconButton(ft.Icons.ADD_ALARM, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        def s_habit():
            p = palette()
            hi = ft.TextField(label="عادة جديدة / New Habit...", expand=True); col = ft.Column(spacing=8); td = date.today().isoformat()
            def load():
                col.controls.clear()
                for hid, nm, st, ld in conn.execute("SELECT id, name, streak, last_done FROM habits"):
                    done = (ld == td)
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=12, content=ft.Row([
                        ft.Column([ft.Text(nm, color=p["text"], weight=ft.FontWeight.BOLD), ft.Text(f"Streak: {st}", color=p["sub"], size=12)], expand=True),
                        ft.ElevatedButton("Done" if done else "Check", disabled=done, on_click=lambda e, i=hid, s=st: (conn.execute("UPDATE habits SET streak=?, last_done=? WHERE id=?", (s+1, td, i)), conn.commit(), load())),
                        ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=hid: (conn.execute("DELETE FROM habits WHERE id=?", (i,)), conn.commit(), load()))
                    ])))
                page.update()
            def add(e):
                if hi.value and hi.value.strip(): conn.execute("INSERT INTO habits (name, streak, last_done) VALUES (?,0,'')", (hi.value.strip(),)); conn.commit(); hi.value = ""; load()
            wrap_page(nav_header(t("t5"), m_prod), ft.Row([hi, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        def s_count():
            p = palette()
            et = ft.TextField(label="المناسبة / Event", expand=True); ed = ft.TextField(label="YYYY-MM-DD", width=135); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for eid, title, d in conn.execute("SELECT id, title, target_date FROM events"):
                    try: msg = f"{max(0, (datetime.strptime(d, '%Y-%m-%d') - datetime.now()).days + 1)} days left"
                    except: msg = "Invalid date"
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=12, content=ft.Row([ft.Column([ft.Text(title, color=p["text"], weight=ft.FontWeight.BOLD), ft.Text(f"{msg} ({d})", color=p["glow"])], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=eid: (conn.execute("DELETE FROM events WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if et.value and ed.value: conn.execute("INSERT INTO events (title, target_date) VALUES (?,?)", (et.value, ed.value)); conn.commit(); et.value = ""; ed.value = ""; load()
            wrap_page(nav_header(t("t6"), m_prod), ft.Row([et, ed, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        # --- Section 2: Finance ---
        def m_fin():
            p = palette()
            def tile(title, ic, col_ic, fn):
                return ft.Container(
                    bgcolor=p["card"], border=ft.border.all(1, p["border"]), border_radius=14, padding=6,
                    on_click=lambda e: fn(),
                    content=ft.ListTile(leading=ft.Icon(ic, color=col_ic), title=ft.Text(title, color=p["text"], weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=p["sub"]))
                )
            wrap_page(
                nav_header(t("cat2"), show_home),
                tile(t("t7"), ft.Icons.RECEIPT_LONG, "#10B981", s_exp),
                tile(t("t8"), ft.Icons.SAVINGS, "#38BDF8", s_sav),
                tile(t("t9"), ft.Icons.HANDSHAKE, "#F43F5E", s_debt),
                tile(t("t10"), ft.Icons.CALCULATE, "#A855F7", s_zak),
            )

        def calc_net_balance():
            inc = out = 0.0
            for tp, a in conn.execute("SELECT type, amount FROM expenses"):
                if tp == "دخل":
                    inc += a
                else:
                    out += a
            return inc - out

        def s_exp():
            p = palette()
            tp = ft.Dropdown(width=110, value="مصروف", options=[ft.dropdown.Option("مصروف"), ft.dropdown.Option("دخل")])
            am = ft.TextField(label="المبلغ / Amount", width=115, keyboard_type=ft.KeyboardType.NUMBER)
            nt = ft.TextField(label="الوصف / Note", expand=True)
            bal = ft.Text("", size=20, weight=ft.FontWeight.BOLD, color=p["glow"])
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for eid, tp_v, a, n in conn.execute("SELECT id, type, amount, note FROM expenses ORDER BY id DESC"):
                    is_in = (tp_v == "دخل")
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=10, content=ft.Row([
                        ft.Icon(ft.Icons.ARROW_DOWNWARD if is_in else ft.Icons.ARROW_UPWARD, color="#10B981" if is_in else "#EF4444"),
                        ft.Text(f"{a:.2f}", color="#10B981" if is_in else "#EF4444", weight=ft.FontWeight.BOLD),
                        ft.Text(n, color=p["text"], expand=True),
                        ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=eid: (conn.execute("DELETE FROM expenses WHERE id=?", (i,)), conn.commit(), load()))
                    ])))
                bal.value = f"{t('balance')}: {calc_net_balance():,.2f}"; page.update()
            def add(e):
                try: val = float(am.value)
                except: notify("Invalid number"); return
                conn.execute("INSERT INTO expenses (type, category, amount, note) VALUES (?,?,?,?)", (tp.value, "عام", val, nt.value or ""))
                conn.commit(); am.value = ""; nt.value = ""; load()
            wrap_page(nav_header(t("t7"), m_fin), bal, ft.Row([tp, am]), ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        def s_sav():
            p = palette()
            g = ft.TextField(label="الهدف / Goal Amount", keyboard_type=ft.KeyboardType.NUMBER)
            m = ft.TextField(label="الادخار الشهري / Monthly Saving", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color=p["glow"])
            def calc(e):
                try:
                    gv, mv = float(g.value), float(m.value)
                    res.value = f"{gv/mv:.1f} months / شهر" if mv > 0 else "Must be > 0"
                except: res.value = "Invalid input"
                page.update()
            wrap_page(nav_header(t("t8"), m_fin), g, m, ft.ElevatedButton("Calculate / احسب", on_click=calc), res)

        def s_debt():
            p = palette()
            ps = ft.TextField(label="الاسم / Person", expand=True)
            kd = ft.Dropdown(width=100, value="لي", options=[ft.dropdown.Option("لي"), ft.dropdown.Option("عليّ")])
            am = ft.TextField(label="المبلغ / Amount", width=110, keyboard_type=ft.KeyboardType.NUMBER)
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for did, person, k, a in conn.execute("SELECT id, person, kind, amount FROM debts ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=10, content=ft.Row([ft.Text(f"{person} ({k}): {a:.2f}", color=p["text"], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=did: (conn.execute("DELETE FROM debts WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                try: val = float(am.value)
                except: return
                if ps.value: conn.execute("INSERT INTO debts (person, kind, amount, due_date) VALUES (?,?,?,'')", (ps.value, kd.value, val)); conn.commit(); ps.value = ""; am.value = ""; load()
            wrap_page(nav_header(t("t9"), m_fin), ft.Row([ps, kd]), ft.Row([am, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        def s_zak():
            p = palette()
            amt = ft.TextField(label="إجمالي المدخرات / Total Savings", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color=p["glow"])
            def calc(e):
                try:
                    v = float(amt.value)
                    res.value = f"Zakat (2.5%): {v * 0.025:,.2f}"
                except: res.value = "Invalid number"
                page.update()
            wrap_page(nav_header(t("t10"), m_fin), amt, ft.ElevatedButton("Calculate / احسب", on_click=calc), res)

        # --- Section 3: Health ---
        def m_health():
            p = palette()
            def tile(title, ic, col_ic, fn):
                return ft.Container(
                    bgcolor=p["card"], border=ft.border.all(1, p["border"]), border_radius=14, padding=6,
                    on_click=lambda e: fn(),
                    content=ft.ListTile(leading=ft.Icon(ic, color=col_ic), title=ft.Text(title, color=p["text"], weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=p["sub"]))
                )
            wrap_page(
                nav_header(t("cat3"), show_home),
                tile(t("t11"), ft.Icons.WATER_DROP, "#38BDF8", s_water),
                tile(t("t12"), ft.Icons.MONITOR_WEIGHT, "#10B981", s_bmi),
                tile(t("t13"), ft.Icons.FINGERPRINT, "#A855F7", s_tasbih),
                tile(t("t14"), ft.Icons.BOOK, "#F43F5E", s_journal),
            )

        def s_water():
            p = palette()
            st = {"c": 0}
            txt = ft.Text("0 / 8 Cups", size=32, weight=ft.FontWeight.BOLD, color=p["glow"])
            def upd(d): st["c"] = max(0, st["c"] + d); txt.value = f"{st['c']} / 8 Cups"; page.update()
            wrap_page(nav_header(t("t11"), m_health), ft.Column([ft.Divider(height=20, color="transparent"), txt, ft.Row([ft.ElevatedButton("+1 Cup", on_click=lambda e: upd(1)), ft.OutlinedButton("-1 Cup", on_click=lambda e: upd(-1))], alignment=ft.MainAxisAlignment.CENTER)], horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        def s_bmi():
            p = palette()
            w = ft.TextField(label="الوزن / Weight (kg)", keyboard_type=ft.KeyboardType.NUMBER)
            h = ft.TextField(label="الطول / Height (cm)", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color=p["glow"])
            def calc(e):
                try:
                    wv, hv = float(w.value), float(h.value) / 100
                    bmi = wv / (hv * hv)
                    cat = "Underweight / نحافة" if bmi < 18.5 else ("Normal / مثالي" if bmi < 25 else ("Overweight / زائد" if bmi < 30 else "Obese / سمنة"))
                    res.value = f"BMI: {bmi:.1f} ({cat})"
                except: res.value = "Invalid input"
                page.update()
            wrap_page(nav_header(t("t12"), m_health), w, h, ft.ElevatedButton("Calculate / احسب", on_click=calc), res)

        def s_tasbih():
            p = palette()
            st = {"n": 0}
            btn = ft.ElevatedButton("0", width=165, height=165, on_click=lambda e: (st.update({"n": st["n"]+1}), setattr(btn, "text", str(st["n"])), page.update()))
            wrap_page(nav_header(t("t13"), m_health), ft.Column([ft.Divider(height=20, color="transparent"), btn, ft.TextButton("Reset / تصفير", on_click=lambda e: (st.update({"n": 0}), setattr(btn, "text", "0"), page.update()))], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=20))

        def s_journal():
            p = palette()
            md = ft.Dropdown(width=130, value="سعيد", options=[ft.dropdown.Option(x) for x in ["سعيد","هادئ","متعب","قلق"]])
            nt = ft.TextField(label="اكتب خاطرة / Write note...", multiline=True, expand=True)
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for jid, d, m, n in conn.execute("SELECT id, entry_date, mood, note FROM journal ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=10, content=ft.Row([ft.Column([ft.Text(f"{d} - {m}", color=p["glow"], weight=ft.FontWeight.BOLD), ft.Text(n, color=p["text"])], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=jid: (conn.execute("DELETE FROM journal WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if nt.value: conn.execute("INSERT INTO journal (entry_date, mood, note) VALUES (?,?,?)", (date.today().isoformat(), md.value, nt.value)); conn.commit(); nt.value = ""; load()
            wrap_page(nav_header(t("t14"), m_health), md, ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        # --- Section 4: Quick Tools & Docs ---
        def m_tools():
            p = palette()
            def tile(title, ic, col_ic, fn):
                return ft.Container(
                    bgcolor=p["card"], border=ft.border.all(1, p["border"]), border_radius=14, padding=6,
                    on_click=lambda e: fn(),
                    content=ft.ListTile(leading=ft.Icon(ic, color=col_ic), title=ft.Text(title, color=p["text"], weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=p["sub"]))
                )
            wrap_page(
                nav_header(t("cat4"), show_home),
                tile(t("t15"), ft.Icons.NOTE_ALT, "#F59E0B", s_notes),
                tile(t("t16"), ft.Icons.SHOPPING_CART, "#10B981", s_shop),
                tile(t("t17"), ft.Icons.PASSWORD, "#A855F7", s_pass),
                tile(t("t18"), ft.Icons.CAKE, "#F43F5E", s_age),
                tile(t("t19"), ft.Icons.SWAP_HORIZ, "#38BDF8", s_unit),
                tile(t("t20"), ft.Icons.DESCRIPTION, "#00B0FF", s_docs),
            )

        def s_notes():
            p = palette()
            ti = ft.TextField(label="العنوان / Title"); ct = ft.TextField(label="المحتوى / Content", multiline=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for nid, title, c in conn.execute("SELECT id, title, content FROM notes ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=10, content=ft.Row([ft.Column([ft.Text(title, color=p["glow"], weight=ft.FontWeight.BOLD), ft.Text(c, color=p["text"])], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=nid: (conn.execute("DELETE FROM notes WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if ti.value or ct.value: conn.execute("INSERT INTO notes (title, content) VALUES (?,?)", (ti.value or "Note", ct.value or "")); conn.commit(); ti.value = ""; ct.value = ""; load()
            wrap_page(nav_header(t("t15"), m_tools), ti, ct, ft.ElevatedButton("Save / حفظ", on_click=add), col); load()

        def s_shop():
            p = palette()
            it = ft.TextField(label="الغرض / Item...", expand=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for sid, item, b in conn.execute("SELECT id, item, bought FROM shopping ORDER BY bought ASC, id DESC"):
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=6, border_radius=10, content=ft.Row([ft.Checkbox(label=item, value=bool(b), expand=True, on_change=lambda e, i=sid: (conn.execute("UPDATE shopping SET bought=? WHERE id=?", (1 if e.control.value else 0, i)), conn.commit(), load())), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=sid: (conn.execute("DELETE FROM shopping WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if it.value: conn.execute("INSERT INTO shopping (item, price, bought) VALUES (?,0,0)", (it.value,)); conn.commit(); it.value = ""; load()
            wrap_page(nav_header(t("t16"), m_tools), ft.Row([it, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=p["accent"], icon_size=36, on_click=add)]), col); load()

        def s_pass():
            p = palette()
            st = ft.TextField(label="الموقع / Site"); us = ft.TextField(label="المستخدم / User"); pw = ft.TextField(label="كلمة المرور / Password", expand=True); col = ft.Column(spacing=6)
            def gen(e): pw.value = "".join(random.choices(string.ascii_letters + string.digits + "!@#$", k=12)); page.update()
            def load():
                col.controls.clear()
                for pid, s, u, p_val in conn.execute("SELECT id, site, username, pass_val FROM passwords ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor=p["card"], border=ft.border.all(1, p["border"]), padding=10, border_radius=10, content=ft.Row([ft.Column([ft.Text(f"{s} ({u})", color=p["glow"], weight=ft.FontWeight.BOLD), ft.Text(p_val, color=p["text"], selectable=True)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=pid: (conn.execute("DELETE FROM passwords WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if st.value and pw.value: conn.execute("INSERT INTO passwords (site, username, pass_val) VALUES (?,?,?)", (st.value, us.value or "", pw.value)); conn.commit(); st.value = us.value = pw.value = ""; load()
            wrap_page(nav_header(t("t17"), m_tools), st, us, ft.Row([pw, ft.OutlinedButton("Generate", on_click=gen)]), ft.ElevatedButton("Save / حفظ", on_click=add), col); load()

        def s_age():
            p = palette()
            bd = ft.TextField(label="تاريخ الميلاد / Birthdate (YYYY-MM-DD)"); res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color=p["glow"])
            def calc(e):
                try:
                    b = datetime.strptime(bd.value.strip(), "%Y-%m-%d").date()
                    days = (date.today() - b).days
                    res.value = f"{days // 365} Years, {(days % 365) // 30} Months ({days} Days)"
                except: res.value = "Format: 1995-05-20"
                page.update()
            wrap_page(nav_header(t("t18"), m_tools), bd, ft.ElevatedButton("Calculate / احسب", on_click=calc), res)

        def s_unit():
            p = palette()
            v = ft.TextField(label="القيمة / Value", keyboard_type=ft.KeyboardType.NUMBER)
            tp = ft.Dropdown(value="cm -> inch", options=[ft.dropdown.Option(x) for x in ["cm -> inch", "inch -> cm", "kg -> lb", "lb -> kg"]])
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color=p["glow"])
            def conv(e):
                try:
                    x = float(v.value)
                    r = x/2.54 if tp.value=="cm -> inch" else (x*2.54 if tp.value=="inch -> cm" else (x*2.20462 if tp.value=="kg -> lb" else x/2.20462))
                    res.value = f"Result: {r:.2f}"
                except: res.value = "Invalid number"
                page.update()
            wrap_page(nav_header(t("t19"), m_tools), v, tp, ft.ElevatedButton("Convert / تحويل", on_click=conv), res)

        def s_docs():
            p = palette()
            out_txt = ft.TextField(label="محتوى الملف / Extracted Text", multiline=True, min_lines=10, max_lines=16, read_only=True)
            status = ft.Text("", color=p["sub"], size=12)
            def on_doc(e: ft.FilePickerResultEvent):
                if e.files and len(e.files) > 0:
                    fp = getattr(e.files[0], "path", None)
                    if fp and os.path.exists(fp):
                        status.value = os.path.basename(fp)
                        try:
                            if fp.lower().endswith(".docx"):
                                import zipfile, xml.etree.ElementTree as ET
                                with zipfile.ZipFile(fp) as z:
                                    xml_content = z.read("word/document.xml")
                                tree = ET.fromstring(xml_content)
                                paragraphs = ["".join(elem.itertext()) for elem in tree.iter() if elem.tag.endswith("}p")]
                                out_txt.value = chr(10).join(paragraphs) or "Empty document"
                            else:
                                with open(fp, "rb") as f:
                                    raw = f.read().decode("latin-1", errors="ignore")
                                import re
                                chunks = re.findall(r"\(([^()]{3,})\)", raw)
                                out_txt.value = " ".join(chunks)[:4000] if chunks else "PDF loaded. Use external viewer for scanned PDFs."
                        except Exception as ex:
                            out_txt.value = f"Error reading file: {ex}"
                        page.update()
            doc_picker = ft.FilePicker(on_result=on_doc)
            def open_doc(e):
                if doc_picker not in page.overlay:
                    page.overlay.append(doc_picker)
                    page.update()
                doc_picker.pick_files(allowed_extensions=["pdf", "docx", "txt"])
            wrap_page(
                nav_header(t("t20"), m_tools),
                ft.ElevatedButton("Select PDF / Word / Text", icon=ft.Icons.UPLOAD_FILE, on_click=open_doc),
                status, out_txt
            )

        # --- Home Screen ---
        def show_home():
            state["view"] = "home"
            p = palette()
            net_bal = calc_net_balance()

            top_bar = ft.Row([
                ft.Container(
                    content=ft.Image(src="icon.png", width=48, height=48, fit=ft.ImageFit.COVER, error_content=ft.Icon(ft.Icons.PERSON, color=p["glow"])),
                    border_radius=24,
                    border=ft.border.all(2, p["glow"])
                ),
                ft.Column([
                    ft.Text(f"{t('welcome')} {info.get('client_name', 'Client')}", size=16, weight=ft.FontWeight.BOLD, color=p["text"]),
                    ft.Text(t("subtitle"), size=11, color=p["sub"])
                ], spacing=1, expand=True),
                ft.OutlinedButton(t("lang_btn"), on_click=toggle_lang, height=34),
                ft.IconButton(ft.Icons.PALETTE, icon_color=p["glow"], tooltip=t("theme_btn"), on_click=cycle_theme),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

            glow_ring = ft.Container(
                width=200, height=200,
                border_radius=100,
                alignment=ft.alignment.center,
                bgcolor=p["card"],
                border=ft.border.all(3, p["glow"]),
                content=ft.Column([
                    ft.Text(f"{net_bal:,.0f}", size=32, weight=ft.FontWeight.BOLD, color=p["text"]),
                    ft.Text(t("balance"), size=12, color=p["sub"]),
                ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)
            )

            bg_controls = ft.Row([
                ft.ElevatedButton(
                    t("bg_btn"),
                    icon=ft.Icons.IMAGE,
                    bgcolor=p["card"],
                    color=p["text"],
                    on_click=open_bg_picker
                ),
                ft.OutlinedButton(
                    t("bg_clear"),
                    icon=ft.Icons.HIDE_IMAGE,
                    on_click=clear_bg,
                    visible=bool(state["bg"])
                )
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10)

            def glass_card(title, sub, ic, accent_c, fn):
                return ft.Container(
                    bgcolor=p["card"],
                    border=ft.border.all(1.2, p["border"]),
                    border_radius=18,
                    padding=16,
                    on_click=lambda e: fn(),
                    content=ft.Row([
                        ft.Container(
                            width=48, height=48, border_radius=14,
                            bgcolor=ft.Colors.with_opacity(0.18, accent_c),
                            border=ft.border.all(1, accent_c),
                            alignment=ft.alignment.center,
                            content=ft.Icon(ic, size=26, color=accent_c)
                        ),
                        ft.Column([
                            ft.Text(title, size=15, weight=ft.FontWeight.BOLD, color=p["text"]),
                            ft.Text(sub, size=11, color=p["sub"], max_lines=2)
                        ], spacing=3, expand=True),
                        ft.Icon(ft.Icons.ARROW_FORWARD_IOS, size=15, color=p["sub"])
                    ], spacing=12)
                )

            render_screen([
                top_bar,
                ft.Container(content=glow_ring, alignment=ft.alignment.center, padding=ft.padding.symmetric(vertical=6)),
                bg_controls,
                glass_card(t("cat1"), t("cat1_sub"), ft.Icons.ACCESS_TIME_FILLED, "#38BDF8", m_prod),
                glass_card(t("cat2"), t("cat2_sub"), ft.Icons.ACCOUNT_BALANCE_WALLET, "#10B981", m_fin),
                glass_card(t("cat3"), t("cat3_sub"), ft.Icons.FAVORITE, "#F43F5E", m_health),
                glass_card(t("cat4"), t("cat4_sub"), ft.Icons.DASHBOARD_CUSTOMIZE, "#A855F7", m_tools),
                ft.Row([
                    ft.TextButton(t("change_pw"), icon=ft.Icons.KEY, on_click=lambda e: show_setup(True))
                ], alignment=ft.MainAxisAlignment.CENTER)
            ], scrollable=True)

        # --- Android 8 Safe Auth Screen (No Stack/Shadow blocking touch) ---
        def fullscreen_auth(controls):
            p = palette()
            page.clean()
            page.padding = 16
            page.bgcolor = p["bg"]

            top_row = ft.Row([
                ft.OutlinedButton(t("lang_btn"), on_click=toggle_lang)
            ], alignment=ft.MainAxisAlignment.END)

            avatar = ft.Container(
                content=ft.Image(
                    src="icon.png",
                    width=110,
                    height=110,
                    fit=ft.ImageFit.COVER,
                    error_content=ft.Icon(ft.Icons.LOCK_PERSON, size=60, color=p["glow"])
                ),
                width=114,
                height=114,
                border_radius=57,
                border=ft.border.all(2.5, p["glow"]),
                alignment=ft.alignment.center
            )

            card = ft.Container(
                content=ft.Column(
                    [avatar] + controls,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                    tight=True
                ),
                bgcolor=p["card"],
                border=ft.border.all(1.5, p["glow"]),
                padding=24,
                border_radius=22
            )

            page.add(
                ft.Column(
                    [
                        top_row,
                        ft.Divider(height=15, color="transparent"),
                        card
                    ],
                    scroll=ft.ScrollMode.AUTO,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    expand=True
                )
            )
            page.update()

        def show_setup(reset=False):
            state["view"] = "setup"
            p = palette()
            p1 = ft.TextField(label=t("new_pw"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            p2 = ft.TextField(label=t("conf_pw"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="#EF4444")
            def save(e):
                if not p1.value or len(p1.value) < 4:
                    err.value = t("pw_short"); page.update(); return
                if p1.value != p2.value:
                    err.value = t("pw_mismatch"); page.update(); return
                conn.execute("INSERT OR REPLACE INTO security (id, password_hash) VALUES (1, ?)", (hash_pw(p1.value),))
                conn.commit()
                show_home()
            fullscreen_auth([
                ft.Text(t("setup_title") if reset else f"{t('welcome')} {info.get('client_name', '')}", size=20, weight=ft.FontWeight.BOLD, color=p["text"], text_align=ft.TextAlign.CENTER),
                p1, p2, err,
                ft.ElevatedButton(t("save_enter"), bgcolor=p["accent"], color="white", on_click=save, width=220, height=46)
            ])

        def show_login(saved_h):
            state["view"] = "login"
            p = palette()
            pw = ft.TextField(label=t("pw_label"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="#EF4444")
            def login(e):
                if pw.value and hash_pw(pw.value) == saved_h:
                    show_home()
                else:
                    err.value = t("pw_wrong"); page.update()
            fullscreen_auth([
                ft.Text(info.get("app_title", "المساعد الشخصي"), size=22, weight=ft.FontWeight.BOLD, color=p["text"], text_align=ft.TextAlign.CENTER),
                pw, err,
                ft.ElevatedButton(t("unlock_btn"), bgcolor=p["accent"], color="white", on_click=login, width=220, height=46)
            ])

        row = conn.execute("SELECT password_hash FROM security WHERE id=1").fetchone()
        if row and row[0]:
            show_login(row[0])
        else:
            show_setup()

    except Exception:
        page.clean()
        page.scroll = ft.ScrollMode.AUTO
        page.add(
            ft.Text("Error:", color="red", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(traceback.format_exc(), color="white", size=12, selectable=True)
        )
        page.update()

ft.app(target=main, assets_dir="assets")
