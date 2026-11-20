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
            except Exception:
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

        def s_habit():
            hi = ft.TextField(label="عادة جديدة...", expand=True); col = ft.Column(spacing=8); td = date.today().isoformat()
            def load():
                col.controls.clear()
                for hid, nm, st, ld in conn.execute("SELECT id, name, streak, last_done FROM habits"):
                    done = (ld == td)
                    col.controls.append(ft.Container(bgcolor="#F3E5F5", padding=10, border_radius=10, content=ft.Row([
                        ft.Column([ft.Text(nm, weight=ft.FontWeight.BOLD), ft.Text(f"الاستمرار: {st} أيام", size=12)], expand=True),
                        ft.ElevatedButton("تم" if done else "إنجاز", disabled=done, on_click=lambda e, i=hid, s=st: (conn.execute("UPDATE habits SET streak=?, last_done=? WHERE id=?", (s+1, td, i)), conn.commit(), load())),
                        ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=hid: (conn.execute("DELETE FROM habits WHERE id=?", (i,)), conn.commit(), load()))
                    ])))
                page.update()
            def add(e):
                if hi.value and hi.value.strip(): conn.execute("INSERT INTO habits (name, streak, last_done) VALUES (?,0,'')", (hi.value.strip(),)); conn.commit(); hi.value = ""; load()
            wrap_page(nav_header("متتبع العادات", m_prod), ft.Row([hi, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_count():
            et = ft.TextField(label="المناسبة", expand=True); ed = ft.TextField(label="YYYY-MM-DD", width=135); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for eid, t, d in conn.execute("SELECT id, title, target_date FROM events"):
                    try: msg = f"متبقي {max(0, (datetime.strptime(d, '%Y-%m-%d') - datetime.now()).days + 1)} يوم"
                    except Exception: msg = "تاريخ غير صالح"
                    col.controls.append(ft.Container(bgcolor="#E0F2F1", padding=10, border_radius=10, content=ft.Row([ft.Column([ft.Text(t, weight=ft.FontWeight.BOLD), ft.Text(f"{msg} ({d})", color="#00897B")], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=eid: (conn.execute("DELETE FROM events WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if et.value and ed.value: conn.execute("INSERT INTO events (title, target_date) VALUES (?,?)", (et.value, ed.value)); conn.commit(); et.value = ""; ed.value = ""; load()
            wrap_page(nav_header("العد التنازلي", m_prod), ft.Row([et, ed, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        # --- القسم 2: المالية ---
        def m_fin():
            wrap_page(
                nav_header("2. الإدارة المالية والشخصية", show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.RECEIPT_LONG, color="#43A047"), title=ft.Text("7. متتبع المصاريف والدخل"), on_click=lambda e: s_exp()),
                ft.ListTile(leading=ft.Icon(ft.Icons.SAVINGS, color="#1E88E5"), title=ft.Text("8. حاسبة هدف الادخار"), on_click=lambda e: s_sav()),
                ft.ListTile(leading=ft.Icon(ft.Icons.HANDSHAKE, color="#E53935"), title=ft.Text("9. سجل الديون والأقساط"), on_click=lambda e: s_debt()),
                ft.ListTile(leading=ft.Icon(ft.Icons.CALCULATE, color="#8E24AA"), title=ft.Text("10. حاسبة الزكاة والميزانية"), on_click=lambda e: s_zak()),
            )

        def s_exp():
            tp = ft.Dropdown(width=100, value="مصروف", options=[ft.dropdown.Option("مصروف"), ft.dropdown.Option("دخل")])
            am = ft.TextField(label="المبلغ", width=100, keyboard_type=ft.KeyboardType.NUMBER)
            nt = ft.TextField(label="الوصف", expand=True)
            bal = ft.Text("الرصيد: 0", size=18, weight=ft.FontWeight.BOLD, color="#43A047")
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear(); inc = out = 0.0
                for eid, t, a, n in conn.execute("SELECT id, type, amount, note FROM expenses ORDER BY id DESC"):
                    if t == "دخل": inc += a
                    else: out += a
                    col.controls.append(ft.Container(bgcolor="#E8F5E9" if t=="دخل" else "#FFEBEE", padding=8, border_radius=8, content=ft.Row([ft.Text(f"{t}: {a}", weight=ft.FontWeight.BOLD), ft.Text(n, expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=eid: (conn.execute("DELETE FROM expenses WHERE id=?", (i,)), conn.commit(), load()))])))
                bal.value = f"الرصيد الصافي: {inc - out:.2f}"; page.update()
            def add(e):
                try: val = float(am.value)
                except Exception: notify("أدخل رقماً صحيحاً"); return
                conn.execute("INSERT INTO expenses (type, category, amount, note) VALUES (?,?,?,?)", (tp.value, "عام", val, nt.value or ""))
                conn.commit(); am.value = ""; nt.value = ""; load()
            wrap_page(nav_header("المصاريف والدخل", m_fin), bal, ft.Row([tp, am]), ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_sav():
            g = ft.TextField(label="المبلغ المستهدف", keyboard_type=ft.KeyboardType.NUMBER)
            m = ft.TextField(label="الادخار الشهري", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#1E88E5")
            def calc(e):
                try:
                    gv, mv = float(g.value), float(m.value)
                    res.value = f"تحتاج إلى {gv/mv:.1f} شهر لتحقيق هدفك" if mv > 0 else "أدخل مبلغاً أكبر من صفر"
                except Exception: res.value = "يرجى إدخال أرقام صحيحة"
                page.update()
            wrap_page(nav_header("حاسبة الادخار", m_fin), g, m, ft.ElevatedButton("احسب المدة", on_click=calc), res)

        def s_debt():
            ps = ft.TextField(label="الاسم", expand=True)
            kd = ft.Dropdown(width=95, value="لي", options=[ft.dropdown.Option("لي"), ft.dropdown.Option("عليّ")])
            am = ft.TextField(label="المبلغ", width=100, keyboard_type=ft.KeyboardType.NUMBER)
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for did, p, k, a in conn.execute("SELECT id, person, kind, amount FROM debts ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor="#FFF3E0", padding=8, border_radius=8, content=ft.Row([ft.Text(f"{p} ({k}): {a}", expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=did: (conn.execute("DELETE FROM debts WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                try: val = float(am.value)
                except Exception: return
                if ps.value: conn.execute("INSERT INTO debts (person, kind, amount, due_date) VALUES (?,?,?,'')", (ps.value, kd.value, val)); conn.commit(); ps.value = ""; am.value = ""; load()
            wrap_page(nav_header("سجل الديون", m_fin), ft.Row([ps, kd]), ft.Row([am, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_zak():
            amt = ft.TextField(label="إجمالي المال المدخر (حول كامل)", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#8E24AA")
            def calc(e):
                try:
                    v = float(amt.value)
                    res.value = f"مقدار الزكاة (2.5%): {v * 0.025:.2f}"
                except Exception: res.value = "أدخل مبلغاً صحيحاً"
                page.update()
            wrap_page(nav_header("حاسبة الزكاة", m_fin), amt, ft.ElevatedButton("احسب الزكاة", on_click=calc), res)

        # --- القسم 3: الصحة ---
        def m_health():
            wrap_page(
                nav_header("3. الصحة ونمط الحياة", show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.WATER_DROP, color="#1E88E5"), title=ft.Text("11. متتبع شرب الماء"), on_click=lambda e: s_water()),
                ft.ListTile(leading=ft.Icon(ft.Icons.MONITOR_WEIGHT, color="#43A047"), title=ft.Text("12. حاسبة كتلة الجسم BMI"), on_click=lambda e: s_bmi()),
                ft.ListTile(leading=ft.Icon(ft.Icons.FINGERPRINT, color="#8E24AA"), title=ft.Text("13. السبحة الإلكترونية"), on_click=lambda e: s_tasbih()),
                ft.ListTile(leading=ft.Icon(ft.Icons.BOOK, color="#E53935"), title=ft.Text("14. مفكرة الامتنان والمزاج"), on_click=lambda e: s_journal()),
            )

        def s_water():
            st = {"c": 0}
            txt = ft.Text("0 / 8 أكواب", size=30, weight=ft.FontWeight.BOLD, color="#1E88E5")
            def upd(d): st["c"] = max(0, st["c"] + d); txt.value = f"{st['c']} / 8 أكواب"; page.update()
            wrap_page(nav_header("شرب الماء", m_health), ft.Column([ft.Divider(height=20), txt, ft.Row([ft.ElevatedButton("+ كوب", on_click=lambda e: upd(1)), ft.OutlinedButton("- كوب", on_click=lambda e: upd(-1))], alignment=ft.MainAxisAlignment.CENTER)], horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        def s_bmi():
            w = ft.TextField(label="الوزن (كجم)", keyboard_type=ft.KeyboardType.NUMBER)
            h = ft.TextField(label="الطول (سم)", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
            def calc(e):
                try:
                    wv, hv = float(w.value), float(h.value) / 100
                    bmi = wv / (hv * hv)
                    cat = "نحافة" if bmi < 18.5 else ("وزن مثالي" if bmi < 25 else ("وزن زائد" if bmi < 30 else "سمنة"))
                    res.value = f"مؤشر الكتلة: {bmi:.1f} ({cat})"
                except Exception: res.value = "أدخل الوزن والطول بشكل صحيح"
                page.update()
            wrap_page(nav_header("حاسبة BMI", m_health), w, h, ft.ElevatedButton("احسب", on_click=calc), res)

        def s_tasbih():
            st = {"n": 0}
            btn = ft.ElevatedButton("0", width=160, height=160, on_click=lambda e: (st.update({"n": st["n"]+1}), setattr(btn, "text", str(st["n"])), page.update()))
            wrap_page(nav_header("السبحة الإلكترونية", m_health), ft.Column([ft.Divider(height=20), btn, ft.TextButton("تصفير", on_click=lambda e: (st.update({"n": 0}), setattr(btn, "text", "0"), page.update()))], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=20))

        def s_journal():
            md = ft.Dropdown(width=120, value="سعيد", options=[ft.dropdown.Option(x) for x in ["سعيد","هادئ","متعب","قلق"]])
            nt = ft.TextField(label="اكتب خاطرة أو نعمة تشكر الله عليها...", multiline=True, expand=True)
            col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for jid, d, m, n in conn.execute("SELECT id, entry_date, mood, note FROM journal ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor="#FCE4EC", padding=8, border_radius=8, content=ft.Row([ft.Column([ft.Text(f"{d} - {m}", weight=ft.FontWeight.BOLD), ft.Text(n)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=jid: (conn.execute("DELETE FROM journal WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if nt.value: conn.execute("INSERT INTO journal (entry_date, mood, note) VALUES (?,?,?)", (date.today().isoformat(), md.value, nt.value)); conn.commit(); nt.value = ""; load()
            wrap_page(nav_header("مفكرة الامتنان", m_health), md, ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        # --- القسم 4: الأدوات السريعة والأمان ---
        def m_tools():
            wrap_page(
                nav_header("4. الأدوات السريعة والأمان", show_home), ft.Divider(),
                ft.ListTile(leading=ft.Icon(ft.Icons.NOTE_ALT, color="#FB8C00"), title=ft.Text("15. الملاحظات السريعة"), on_click=lambda e: s_notes()),
                ft.ListTile(leading=ft.Icon(ft.Icons.SHOPPING_CART, color="#43A047"), title=ft.Text("16. قائمة التسوق"), on_click=lambda e: s_shop()),
                ft.ListTile(leading=ft.Icon(ft.Icons.PASSWORD, color="#8E24AA"), title=ft.Text("17. خزنة كلمات المرور ومولدها"), on_click=lambda e: s_pass()),
                ft.ListTile(leading=ft.Icon(ft.Icons.CAKE, color="#E53935"), title=ft.Text("18. حاسبة العمر الدقيقة"), on_click=lambda e: s_age()),
                ft.ListTile(leading=ft.Icon(ft.Icons.SWAP_HORIZ, color="#1E88E5"), title=ft.Text("19. محول الوحدات (طول/وزن)"), on_click=lambda e: s_unit()),
                ft.ListTile(leading=ft.Icon(ft.Icons.QR_CODE, color="#00897B"), title=ft.Text("20. صانع رمز QR"), on_click=lambda e: s_qr()),
                ft.ListTile(leading=ft.Icon(ft.Icons.PHOTO_LIBRARY, color="#3949AB"), title=ft.Text("21. الخزنة الخاصة"), on_click=lambda e: s_vault()),
            )

        def s_notes():
            ti = ft.TextField(label="العنوان"); ct = ft.TextField(label="المحتوى", multiline=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for nid, t, c in conn.execute("SELECT id, title, content FROM notes ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor="#FFFDE7", padding=8, border_radius=8, content=ft.Row([ft.Column([ft.Text(t, weight=ft.FontWeight.BOLD), ft.Text(c)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=nid: (conn.execute("DELETE FROM notes WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if ti.value or ct.value: conn.execute("INSERT INTO notes (title, content) VALUES (?,?)", (ti.value or "بدون عنوان", ct.value or "")); conn.commit(); ti.value = ""; ct.value = ""; load()
            wrap_page(nav_header("الملاحظات", m_tools), ti, ct, ft.ElevatedButton("حفظ الملاحظة", on_click=add), ft.Divider(), col); load()

        def s_shop():
            it = ft.TextField(label="الغرض...", expand=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for sid, item, b in conn.execute("SELECT id, item, bought FROM shopping ORDER BY bought ASC, id DESC"):
                    col.controls.append(ft.Row([ft.Checkbox(label=item, value=bool(b), expand=True, on_change=lambda e, i=sid: (conn.execute("UPDATE shopping SET bought=? WHERE id=?", (1 if e.control.value else 0, i)), conn.commit(), load())), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=sid: (conn.execute("DELETE FROM shopping WHERE id=?", (i,)), conn.commit(), load()))]))
                page.update()
            def add(e):
                if it.value: conn.execute("INSERT INTO shopping (item, price, bought) VALUES (?,0,0)", (it.value,)); conn.commit(); it.value = ""; load()
            wrap_page(nav_header("قائمة التسوق", m_tools), ft.Row([it, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

        def s_pass():
            st = ft.TextField(label="الموقع/التطبيق"); us = ft.TextField(label="اسم المستخدم"); pw = ft.TextField(label="كلمة المرور", expand=True); col = ft.Column(spacing=6)
            def gen(e): pw.value = "".join(random.choices(string.ascii_letters + string.digits + "!@#$", k=12)); page.update()
            def load():
                col.controls.clear()
                for pid, s, u, p in conn.execute("SELECT id, site, username, pass_val FROM passwords ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor="#F3E5F5", padding=8, border_radius=8, content=ft.Row([ft.Column([ft.Text(f"{s} ({u})", weight=ft.FontWeight.BOLD), ft.Text(p, selectable=True)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=pid: (conn.execute("DELETE FROM passwords WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if st.value and pw.value: conn.execute("INSERT INTO passwords (site, username, pass_val) VALUES (?,?,?)", (st.value, us.value or "", pw.value)); conn.commit(); st.value = us.value = pw.value = ""; load()
            wrap_page(nav_header("خزنة كلمات المرور", m_tools), st, us, ft.Row([pw, ft.OutlinedButton("توليد", on_click=gen)]), ft.ElevatedButton("حفظ", on_click=add), ft.Divider(), col); load()

        def s_age():
            bd = ft.TextField(label="تاريخ الميلاد (YYYY-MM-DD)"); res = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
            def calc(e):
                try:
                    b = datetime.strptime(bd.value.strip(), "%Y-%m-%d").date()
                    days = (date.today() - b).days
                    res.value = f"عمرك: {days // 365} سنة و {(days % 365) // 30} شهر ({days} يوم)"
                except Exception: res.value = "الصيغة الصحيحة: 1995-05-20"
                page.update()
            wrap_page(nav_header("حاسبة العمر", m_tools), bd, ft.ElevatedButton("احسب العمر", on_click=calc), res)

        def s_unit():
            v = ft.TextField(label="القيمة", keyboard_type=ft.KeyboardType.NUMBER)
            tp = ft.Dropdown(value="سم إلى إنش", options=[ft.dropdown.Option(x) for x in ["سم إلى إنش", "إنش إلى سم", "كجم إلى باوند", "باوند إلى كجم"]])
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
            def conv(e):
                try:
                    x = float(v.value)
                    r = x/2.54 if tp.value=="سم إلى إنش" else (x*2.54 if tp.value=="إنش إلى سم" else (x*2.20462 if tp.value=="كجم إلى باوند" else x/2.20462))
                    res.value = f"النتيجة: {r:.2f}"
                except Exception: res.value = "أدخل رقماً صحيحاً"
                page.update()
            wrap_page(nav_header("محول الوحدات", m_tools), v, tp, ft.ElevatedButton("تحويل", on_click=conv), res)

        def s_qr():
            tx = ft.TextField(label="اكتب الرابط أو النص هنا")
            img = ft.Image(src="icon.png", width=180, height=180, visible=False)
            def make(e):
                if tx.value:
                    q = urllib.parse.quote(tx.value)
                    img.src = f"https://api.qrserver.com/v1/create-qr-code/?size=200x200&data={q}"
                    img.visible = True; page.update()
            wrap_page(nav_header("صانع QR", m_tools), tx, ft.ElevatedButton("إنشاء الرمز", on_click=make), img)

        def s_vault():
            ti = ft.TextField(label="عنوان المعلومة السرية"); ct = ft.TextField(label="المحتوى السري", multiline=True); col = ft.Column(spacing=6)
            def load():
                col.controls.clear()
                for vid, t, b in conn.execute("SELECT id, title, img_b64 FROM vault_photos ORDER BY id DESC"):
                    col.controls.append(ft.Container(bgcolor="#E8EAF6", padding=8, border_radius=8, content=ft.Row([ft.Column([ft.Text(t, weight=ft.FontWeight.BOLD), ft.Text(b, selectable=True)], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=vid: (conn.execute("DELETE FROM vault_photos WHERE id=?", (i,)), conn.commit(), load()))])))
                page.update()
            def add(e):
                if ti.value and ct.value: conn.execute("INSERT INTO vault_photos (title, img_b64) VALUES (?,?)", (ti.value, ct.value)); conn.commit(); ti.value = ct.value = ""; load()
            wrap_page(nav_header("الخزنة الخاصة", m_tools), ti, ct, ft.ElevatedButton("حفظ بأمان", on_click=add), ft.Divider(), col); load()

        # --- الواجهة الرئيسية وشاشات الدخول ---
        def show_home():
            header = ft.Row([
                ft.Image(src="icon.png", width=65, height=65, border_radius=ft.border_radius.all(32.5)),
                ft.Column([
                    ft.Text(f"أهلاً بك، {info.get('client_name', 'عميلنا العزيز')}", size=20, weight=ft.FontWeight.BOLD),
                    ft.Text("مساعدك الشخصي المتكامل (21 أداة)", size=13, color=ft.Colors.GREY_700)
                ], spacing=2)
            ])
            def card(t, s, ic, bg, fn):
                return ft.Container(bgcolor=bg, padding=16, border_radius=15, on_click=lambda e: fn(), content=ft.Row([
                    ft.Icon(ic, size=34, color="white"),
                    ft.Column([ft.Text(t, size=16, weight=ft.FontWeight.BOLD, color="white"), ft.Text(s, size=11, color="white70")], expand=True),
                    ft.Icon(ft.Icons.ARROW_FORWARD_IOS, size=16, color="white")
                ]))
            wrap_page(header, ft.Divider(height=20), ft.Column([
                card("1. إدارة الوقت والمهام (6 أدوات)", "المهام، بومودورو، الجدول، الأدوية، العادات، العد التنازلي", ft.Icons.ACCESS_TIME_FILLED, "#1E88E5", m_prod),
                card("2. الإدارة المالية والشخصية (4 أدوات)", "المصاريف، الادخار، الديون، حاسبة الزكاة", ft.Icons.ACCOUNT_BALANCE_WALLET, "#43A047", m_fin),
                card("3. الصحة ونمط الحياة (4 أدوات)", "شرب الماء، BMI والسعرات، السبحة، مفكرة الامتنان", ft.Icons.FAVORITE, "#E53935", m_health),
                card("4. الأدوات السريعة والأمان (7 أدوات)", "الملاحظات، التسوق، كلمات المرور، العمر، الوحدات، QR، الخزنة", ft.Icons.LOCK_PERSON, "#8E24AA", m_tools),
            ], spacing=12), ft.Divider(height=15), ft.TextButton("تغيير كلمة السر", icon=ft.Icons.KEY, on_click=lambda e: show_setup(True)))

        def fullscreen_auth(controls):
            page.clean()
            page.padding = 0
            page.scroll = None
            bg = ft.Image(src="icon.png", width=page.width or 450, height=page.height or 850, expand=True)
            box = ft.Container(
                content=ft.Column(controls, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12, tight=True),
                bgcolor=ft.Colors.with_opacity(0.88, ft.Colors.WHITE),
                padding=25, margin=20, border_radius=20
            )
            page.add(ft.Stack([bg, ft.Container(content=box, alignment=ft.alignment.center, expand=True)], expand=True))

        def show_setup(reset=False):
            p1 = ft.TextField(label="كلمة السر الجديدة", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            p2 = ft.TextField(label="تأكيد كلمة السر", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="red")
            def save(e):
                if not p1.value or len(p1.value) < 4:
                    err.value = "4 أحرف/أرقام على الأقل"; page.update(); return
                if p1.value != p2.value:
                    err.value = "غير متطابقتين"; page.update(); return
                conn.execute("INSERT OR REPLACE INTO security (id, password_hash) VALUES (1, ?)", (hash_pw(p1.value),))
                conn.commit()
                show_home()
            fullscreen_auth([
                ft.Text("تعيين كلمة سر" if reset else f"مرحباً {info.get('client_name', 'عميلنا العزيز')}!", size=22, weight=ft.FontWeight.BOLD),
                p1, p2, err, ft.ElevatedButton("حفظ ودخول", on_click=save, width=220, height=45)
            ])

        def show_login(saved_h):
            pw = ft.TextField(label="كلمة السر", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="red")
            def login(e):
                if pw.value and hash_pw(pw.value) == saved_h:
                    show_home()
                else:
                    err.value = "كلمة السر غير صحيحة"; page.update()
            fullscreen_auth([
                ft.Text(info.get("app_title", "المساعد الشخصي"), size=22, weight=ft.FontWeight.BOLD),
                pw, err, ft.ElevatedButton("فتح التطبيق", on_click=login, width=220, height=45)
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
            ft.Text("حدث خطأ أثناء تشغيل التطبيق:", color="red", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(traceback.format_exc(), color="black", size=12, selectable=True)
        )

ft.app(main)
