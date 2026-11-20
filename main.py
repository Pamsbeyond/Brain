import flet as ft
import json, sqlite3, hashlib, os, traceback, asyncio, random, string, urllib.parse
from datetime import datetime, date

def get_db_path():
    storage = os.getenv("FLET_APP_STORAGE_DATA")
    if storage and os.path.exists(storage):
        return os.path.join(storage, "user_vault.db")
    return "user_vault.db"

def init_db():
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    for q in [
        "CREATE TABLE IF NOT EXISTS security (id INTEGER PRIMARY KEY, password_hash TEXT)",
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
        "CREATE TABLE IF NOT EXISTS vault_photos (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, img_b64 TEXT)"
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

def main(page: ft.Page):
    try:
        conn = init_db()
        info = load_info()
        page.title = info.get("app_title", "المساعد الشخصي")
        page.rtl = True
        page.theme_mode = ft.ThemeMode.LIGHT

        def notify(msg):
            page.open(ft.SnackBar(ft.Text(msg)))

        def nav_header(title, back_fn):
            return ft.Row([
                ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=lambda e: back_fn()),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, expand=True)
            ])

        def wrap_page(*controls):
            page.clean()
            page.padding = 15
            page.scroll = ft.ScrollMode.AUTO
            page.add(*controls)

        # --- القسم 1: الوقت والمهام ---
        def m_prod():
            wrap_page(
                nav_header("1. إدارة الوقت والمهام", show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.CHECK_CIRCLE, color="#1E88E5"), title=ft.Text("1. قائمة المهام والأولويات"), on_click=lambda e: s_todo()),
                ft.ListTile(leading=ft.Icon(ft.Icons.TIMER, color="#E53935"), title=ft.Text("2. مؤقت بومودورو (25/5)"), on_click=lambda e: s_pomo()),
                ft.ListTile(leading=ft.Icon(ft.Icons.CALENDAR_MONTH, color="#43A047"), title=ft.Text("3. الجدول الأسبوعي"), on_click=lambda e: s_sched()),
                ft.ListTile(leading=ft.Icon(ft.Icons.NOTIFICATIONS_ACTIVE, color="#FB8C00"), title=ft.Text("4. تذكير الأدوية والمواعيد"), on_click=lambda e: s_rem()),
                ft.ListTile(leading=ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT, color="#8E24AA"), title=ft.Text("5. متتبع العادات اليومية"), on_click=lambda e: s_habit()),
                ft.ListTile(leading=ft.Icon(ft.Icons.HOURGLASS_BOTTOM, color="#00897B"), title=ft.Text("6. العد التنازلي للمناسبات"), on_click=lambda e: s_count()),
            )

        def s_todo():
            t_in = ft.TextField(label="المهمة...", expand=True)
            p_dd = ft.Dropdown(width=105, value="متوسط", options=[ft.dropdown.Option(x) for x in ["عاجل","متوسط","عادي"]])
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for tid, title, prio, done in conn.execute("SELECT id, title, priority, done FROM tasks WHERE reminder_time IS NULL ORDER BY done ASC, id DESC"):
                    c = "#E53935" if prio=="عاجل" else ("#FB8C00" if prio=="متوسط" else "#43A047")
                    col.controls.append(ft.Container(bgcolor="#F5F5F5", padding=8, border_radius=8, content=ft.Row([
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
            wrap_page(nav_header("قائمة المهام", m_prod), ft.Row([t_in, p_dd, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_pomo():
            st = {"sec": 1500, "run": False}
            txt = ft.Text("25:00", size=48, weight=ft.FontWeight.BOLD, color="#1E88E5")
            async def tick():
                while st["run"] and st["sec"] > 0:
                    await asyncio.sleep(1)
                    if not st["run"]: break
                    st["sec"] -= 1; m, s = divmod(st["sec"], 60); txt.value = f"{m:02d}:{s:02d}"; page.update()
                if st["sec"] == 0 and st["run"]: st["run"] = False; notify("انتهى الوقت!")
            wrap_page(nav_header("مؤقت بومودورو", lambda: (st.update({"run": False}), m_prod())), ft.Column([
                ft.Divider(height=20), txt,
                ft.Row([ft.ElevatedButton("بدء", on_click=lambda e: (st.update({"run": True}), page.run_task(tick)) if not st["run"] else None), ft.ElevatedButton("إيقاف", on_click=lambda e: st.update({"run": False}))], alignment=ft.MainAxisAlignment.CENTER),
                ft.Row([ft.OutlinedButton("عمل 25د", on_click=lambda e: (st.update({"run": False, "sec": 1500}), setattr(txt, "value", "25:00"), page.update())), ft.OutlinedButton("راحة 5د", on_click=lambda e: (st.update({"run": False, "sec": 300}), setattr(txt, "value", "05:00"), page.update()))], alignment=ft.MainAxisAlignment.CENTER)
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15))

        def s_sched():
            d_dd = ft.Dropdown(width=115, value="السبت", options=[ft.dropdown.Option(d) for d in ["السبت","الأحد","الاثنين","الثلاثاء","الأربعاء","الخميس","الجمعة"]])
            tm = ft.TextField(label="الوقت", width=110); ac = ft.TextField(label="الموعد", expand=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for sid, d, t, a in conn.execute("SELECT id, day, time_slot, activity FROM schedule ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor="#E8F5E9", padding=8, border_radius=8, content=ft.Row([ft.Text(f"{d} ({t})", weight=ft.FontWeight.BOLD), ft.Text(a, expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=sid: (conn.execute("DELETE FROM schedule WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if ac.value and ac.value.strip(): conn.execute("INSERT INTO schedule (day, time_slot, activity) VALUES (?,?,?)", (d_dd.value, tm.value or "", ac.value)); conn.commit(); ac.value = ""; load()
            wrap_page(nav_header("الجدول الأسبوعي", m_prod), ft.Row([d_dd, tm]), ft.Row([ac, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_rem():
            rt = ft.TextField(label="الدواء/الموعد", expand=True); rh = ft.TextField(label="الساعة", width=110); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for rid, t, h in conn.execute("SELECT id, title, reminder_time FROM tasks WHERE reminder_time IS NOT NULL ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor="#FFF3E0", padding=8, border_radius=8, content=ft.Row([ft.Icon(ft.Icons.ALARM, color="#FB8C00"), ft.Text(f"{t} - {h}", expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=rid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if rt.value and rt.value.strip(): conn.execute("INSERT INTO tasks (title, priority, reminder_time) VALUES (?,'عاجل',?)", (rt.value, rh.value or "")); conn.commit(); rt.value = ""; rh.value = ""; notify("تم الحفظ"); load()
            wrap_page(nav_header("تذكير الأدوية", m_prod), ft.Row([rt, rh, ft.IconButton(ft.Icons.ADD_ALARM, icon_size=35, on_click=add)]), ft.Divider(), col); load()

