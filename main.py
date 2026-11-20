import flet as ft
import json, sqlite3, hashlib, os, traceback, asyncio, random, string, urllib.parse, shutil, zipfile, re
import xml.etree.ElementTree as ET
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
        "CREATE TABLE IF NOT EXISTS vault_photos (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, img_b64 TEXT)",
        "CREATE TABLE IF NOT EXISTS places (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, lat TEXT, lon TEXT)"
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
    return {"client_name": "العميل المميز", "app_title": "المساعد الشخصي"}

def read_doc_text(filepath):
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".docx":
        with zipfile.ZipFile(filepath) as z:
            xml_content = z.read("word/document.xml")
        tree = ET.fromstring(xml_content)
        paras = []
        for p in tree.iter():
            if p.tag.endswith("}p"):
                texts = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                if texts:
                    paras.append("".join(texts))
        return "\n".join(paras) if paras else "لا يوجد نص مقروء داخل الملف."
    elif ext == ".pdf":
        with open(filepath, "rb") as f:
            raw = f.read()
        chunks = re.findall(rb"\(([^()]{2,200})\)", raw)
        decoded = []
        for c in chunks:
            try:
                s = c.decode("utf-8", errors="ignore").strip()
                if any(ch.isalnum() for ch in s):
                    decoded.append(s)
            except:
                pass
        return "\n".join(decoded[:150]) if decoded else "هذا الـ PDF مصوّر أو مشفّر. استخدم زر الفتح الخارجي لعرضه كاملاً."
    else:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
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
            "bg": get_set("bg_path", ""),
            "quick": get_set("quick_unlock", "1")
        }

        TR = {
            "welcome_back": ("مرحباً بعودتك", "Welcome Back"),
            "wallet_bal": ("الرصيد الصافي", "Net Wallet Balance"),
            "add_tx": ("+ إضافة", "+ Add"),
            "send_exp": ("مصروف", "Expense"),
            "recv_inc": ("دخل", "Income"),
            "cat_time": ("الوقت والمهام", "Time & Tasks"),
            "cat_time_s": ("6 أدوات ذكية", "6 Smart Tools"),
            "cat_fin": ("المالية والديون", "Finance & Debts"),
            "cat_fin_s": ("4 أدوات مالية", "4 Money Tools"),
            "cat_health": ("الصحة والحياة", "Health & Life"),
            "cat_health_s": ("4 أدوات يومية", "4 Daily Tools"),
            "cat_tools": ("الخرائط والملفات", "Maps & Docs"),
            "cat_tools_s": ("9 أدوات متقدمة", "9 Pro Tools"),
            "bg_btn": ("الخلفية", "Wallpaper"),
            "clr_bg": ("إزالة", "Clear"),
            "ch_pw": ("كلمة السر", "Password"),
            "quick_btn": ("فتح سريع / بصمة الوجه", "Quick / Face ID Unlock"),
            "open_btn": ("دخول التطبيق", "Unlock App"),
            "save_btn": ("حفظ ودخول", "Save & Enter"),
            "pw_lbl": ("كلمة السر", "Password"),
            "new_pw": ("كلمة السر الجديدة", "New Password"),
            "conf_pw": ("تأكيد كلمة السر", "Confirm Password"),
            "set_pw_t": ("تعيين كلمة سر", "Set Password"),
            "quick_sw": ("تفعيل الفتح السريع / بصمة الوجه", "Enable Quick / Face ID"),
            "bg_ok": ("تم تحديث الخلفية بنجاح", "Wallpaper updated"),
        }

        def t(key):
            pair = TR.get(key, (key, key))
            return pair[0] if state["lang"] == "ar" else pair[1]

        def apply_theme():
            page.title = info.get("app_title", "Personal Assistant")
            page.rtl = (state["lang"] == "ar")
            if state["theme"] == "light":
                page.theme_mode = ft.ThemeMode.LIGHT
                page.bgcolor = "#F0F4F8"
            elif state["theme"] == "navy":
                page.theme_mode = ft.ThemeMode.DARK
                page.bgcolor = "#0A192F"
            else:
                page.theme_mode = ft.ThemeMode.DARK
                page.bgcolor = "#05070D"

        apply_theme()

        def is_dark():
            return state["theme"] != "light"

        def card_bg():
            if state["theme"] == "light":
                return ft.Colors.with_opacity(0.92, "#FFFFFF")
            elif state["theme"] == "navy":
                return ft.Colors.with_opacity(0.82, "#112240")
            return ft.Colors.with_opacity(0.78, "#101626")

        def txt_color():
            return "#FFFFFF" if is_dark() else "#0F172A"

        def sub_color():
            return "#94A3B8" if is_dark() else "#475569"

        def notify(msg):
            page.open(ft.SnackBar(ft.Text(msg)))

        def on_bg_picked(e: ft.FilePickerResultEvent):
            try:
                if e.files and len(e.files) > 0 and e.files[0].path:
                    src = e.files[0].path
                    ext = os.path.splitext(src)[1] or ".jpg"
                    dst = os.path.join(get_storage_dir(), f"custom_bg{ext}")
                    shutil.copyfile(src, dst)
                    state["bg"] = dst
                    put_set("bg_path", dst)
                    notify(t("bg_ok"))
                    show_home()
            except Exception as ex:
                notify(f"Error: {ex}")

        bg_picker = ft.FilePicker(on_result=on_bg_picked)
        page.overlay.append(bg_picker)

        doc_display = ft.Text("", size=13, selectable=True)
        doc_title = ft.Text("", size=15, weight=ft.FontWeight.BOLD, color="#38BDF8")
        last_doc_path = {"p": ""}

        def on_doc_picked(e: ft.FilePickerResultEvent):
            try:
                if e.files and len(e.files) > 0 and e.files[0].path:
                    p = e.files[0].path
                    last_doc_path["p"] = p
                    doc_title.value = os.path.basename(p)
                    doc_display.value = read_doc_text(p)
                    page.update()
            except Exception as ex:
                doc_display.value = f"Error: {ex}"
                page.update()

        doc_picker = ft.FilePicker(on_result=on_doc_picked)
        page.overlay.append(doc_picker)

        def nav_header(title, back_fn):
            return ft.Row([
                ft.Container(
                    bgcolor=card_bg(), border_radius=12,
                    border=ft.border.all(1, ft.Colors.with_opacity(0.2, "#38BDF8")),
                    content=ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_color=txt_color(), on_click=lambda e: back_fn())
                ),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=txt_color(), expand=True)
            ])

        def wrap_page(*controls):
            page.clean()
            page.padding = 0
            page.scroll = None
            layers = []
            if state["bg"] and os.path.exists(state["bg"]):
                layers.append(ft.Image(src=state["bg"], fit=ft.ImageFit.COVER, opacity=0.35, expand=True))
            elif is_dark():
                layers.append(ft.Container(
                    expand=True,
                    gradient=ft.RadialGradient(
                        center=ft.Alignment(0.0, -0.55),
                        radius=1.1,
                        colors=["#1D4ED8", "#0B1530", "#05070D"] if state["theme"] == "cyber" else ["#1E3A8A", "#0A192F", "#060D1A"]
                    )
                ))
            content_col = ft.Container(
                expand=True, padding=16,
                content=ft.Column(list(controls), scroll=ft.ScrollMode.AUTO, spacing=12)
            )
            layers.append(content_col)
            page.add(ft.Stack(layers, expand=True))

        def glass_box(content, pad=12, radius=16, glow=False):
            return ft.Container(
                bgcolor=card_bg(), padding=pad, border_radius=radius,
                border=ft.border.all(1.5 if glow else 1, ft.Colors.with_opacity(0.45 if glow else 0.15, "#38BDF8")),
                shadow=ft.BoxShadow(blur_radius=20, color=ft.Colors.with_opacity(0.25, "#2563EB")) if glow else None,
                content=content
            )

        # --- القسم 1: الوقت والمهام ---
        def m_prod():
            items = [
                ("قائمة المهام والأولويات" if state["lang"]=="ar" else "Tasks & Priorities", ft.Icons.CHECK_CIRCLE, "#38BDF8", s_todo),
                ("مؤقت بومودورو (25/5)" if state["lang"]=="ar" else "Pomodoro Timer", ft.Icons.TIMER, "#F43F5E", s_pomo),
                ("الجدول الأسبوعي" if state["lang"]=="ar" else "Weekly Schedule", ft.Icons.CALENDAR_MONTH, "#10B981", s_sched),
                ("تذكير الأدوية والمواعيد" if state["lang"]=="ar" else "Meds & Reminders", ft.Icons.NOTIFICATIONS_ACTIVE, "#F59E0B", s_rem),
                ("متتبع العادات اليومية" if state["lang"]=="ar" else "Daily Habit Tracker", ft.Icons.LOCAL_FIRE_DEPARTMENT, "#A855F7", s_habit),
                ("العد التنازلي للمناسبات" if state["lang"]=="ar" else "Event Countdown", ft.Icons.HOURGLASS_BOTTOM, "#14B8A6", s_count),
            ]
            wrap_page(nav_header(t("cat_time"), show_home), *[
                glass_box(ft.ListTile(leading=ft.Icon(ic, color=cl, size=28), title=ft.Text(lb, color=txt_color(), weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=sub_color()), on_click=lambda e, f=fn: f()), pad=4)
                for lb, ic, cl, fn in items
            ])

        def s_todo():
            t_in = ft.TextField(label="المهمة..." if state["lang"]=="ar" else "Task...", expand=True)
            p_dd = ft.Dropdown(width=105, value="عاجل", options=[ft.dropdown.Option(x) for x in ["عاجل","متوسط","عادي"]])
            col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for tid, title, prio, done in conn.execute("SELECT id, title, priority, done FROM tasks WHERE reminder_time IS NULL ORDER BY done ASC, id DESC"):
                    c = "#EF4444" if prio=="عاجل" else ("#F59E0B" if prio=="متوسط" else "#10B981")
                    col.controls.append(glass_box(ft.Row([
                        ft.Checkbox(value=bool(done), on_change=lambda e, i=tid: (conn.execute("UPDATE tasks SET done=? WHERE id=?", (1 if e.control.value else 0, i)), conn.commit(), load())),
                        ft.Text(title, expand=True, color=txt_color()),
                        ft.Container(ft.Text(prio, color="white", size=11), bgcolor=c, padding=5, border_radius=8),
                        ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=tid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))
                    ]), pad=6))
                page.update()
            def add(e):
                if t_in.value and t_in.value.strip():
                    conn.execute("INSERT INTO tasks (title, priority) VALUES (?,?)", (t_in.value.strip(), p_dd.value))
                    conn.commit(); t_in.value = ""; load()
            wrap_page(nav_header("المهام" if state["lang"]=="ar" else "Tasks", m_prod), glass_box(ft.Row([t_in, p_dd, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#38BDF8", on_click=add)])), col); load()

        def s_pomo():
            st = {"sec": 1500, "run": False}
            txt = ft.Text("25:00", size=52, weight=ft.FontWeight.BOLD, color="#38BDF8")
            async def tick():
                while st["run"] and st["sec"] > 0:
                    await asyncio.sleep(1)
                    if not st["run"]: break
                    st["sec"] -= 1; m, s = divmod(st["sec"], 60); txt.value = f"{m:02d}:{s:02d}"; page.update()
                if st["sec"] == 0 and st["run"]: st["run"] = False; notify("Done!")
            wrap_page(nav_header("Pomodoro", lambda: (st.update({"run": False}), m_prod())), glass_box(ft.Column([
                txt,
                ft.Row([ft.ElevatedButton("Start", on_click=lambda e: (st.update({"run": True}), page.run_task(tick)) if not st["run"] else None), ft.OutlinedButton("Stop", on_click=lambda e: st.update({"run": False}))], alignment=ft.MainAxisAlignment.CENTER),
                ft.Row([ft.TextButton("25m", on_click=lambda e: (st.update({"run": False, "sec": 1500}), setattr(txt, "value", "25:00"), page.update())), ft.TextButton("5m", on_click=lambda e: (st.update({"run": False, "sec": 300}), setattr(txt, "value", "05:00"), page.update()))], alignment=ft.MainAxisAlignment.CENTER)
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15), pad=25, glow=True))

        def s_sched():
            d_dd = ft.Dropdown(width=115, value="السبت", options=[ft.dropdown.Option(d) for d in ["السبت","الأحد","الاثنين","الثلاثاء","الأربعاء","الخميس","الجمعة"]])
            tm = ft.TextField(label="الوقت", width=110); ac = ft.TextField(label="الموعد", expand=True); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for sid, d, t_s, a in conn.execute("SELECT id, day, time_slot, activity FROM schedule ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Text(f"{d} ({t_s})", weight=ft.FontWeight.BOLD, color="#38BDF8"), ft.Text(a, expand=True, color=txt_color()), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=sid: (conn.execute("DELETE FROM schedule WHERE id=?", (i,)), conn.commit(), load()))]), pad=8))
                page.update()
            def add(e):
                if ac.value and ac.value.strip(): conn.execute("INSERT INTO schedule (day, time_slot, activity) VALUES (?,?,?)", (d_dd.value, tm.value or "", ac.value)); conn.commit(); ac.value = ""; load()
            wrap_page(nav_header("Schedule", m_prod), glass_box(ft.Column([ft.Row([d_dd, tm]), ft.Row([ac, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#38BDF8", on_click=add)])])), col); load()

        def s_rem():
            rt = ft.TextField(label="الدواء/الموعد", expand=True); rh = ft.TextField(label="الساعة", width=110); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for rid, title, h in conn.execute("SELECT id, title, reminder_time FROM tasks WHERE reminder_time IS NOT NULL ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Icon(ft.Icons.ALARM, color="#F59E0B"), ft.Text(f"{title} - {h}", expand=True, color=txt_color()), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=rid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))]), pad=8))
                page.update()
            def add(e):
                if rt.value and rt.value.strip(): conn.execute("INSERT INTO tasks (title, priority, reminder_time) VALUES (?,'عاجل',?)", (rt.value, rh.value or "")); conn.commit(); rt.value = ""; rh.value = ""; notify("Saved"); load()
            wrap_page(nav_header("Reminders", m_prod), glass_box(ft.Row([rt, rh, ft.IconButton(ft.Icons.ADD_ALARM, icon_size=36, icon_color="#F59E0B", on_click=add)])), col); load()

        def s_habit():
            hi = ft.TextField(label="عادة جديدة...", expand=True); col = ft.Column(spacing=8); td = date.today().isoformat()
            def load():
                col.controls.clear()
                for hid, nm, st_c, ld in conn.execute("SELECT id, name, streak, last_done FROM habits"):
                    done = (ld == td)
                    col.controls.append(glass_box(ft.Row([
                        ft.Column([ft.Text(nm, weight=ft.FontWeight.BOLD, color=txt_color()), ft.Text(f"Streak: {st_c}", size=12, color="#38BDF8")], expand=True),
                        ft.ElevatedButton("Done" if done else "+1", disabled=done, on_click=lambda e, i=hid, s=st_c: (conn.execute("UPDATE habits SET streak=?, last_done=? WHERE id=?", (s+1, td, i)), conn.commit(), load())),
                        ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=hid: (conn.execute("DELETE FROM habits WHERE id=?", (i,)), conn.commit(), load()))
                    ]), pad=10))
                page.update()
            def add(e):
                if hi.value and hi.value.strip(): conn.execute("INSERT INTO habits (name, streak, last_done) VALUES (?,0,'')", (hi.value.strip(),)); conn.commit(); hi.value = ""; load()
            wrap_page(nav_header("Habits", m_prod), glass_box(ft.Row([hi, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#A855F7", on_click=add)])), col); load()

        def s_count():
            et = ft.TextField(label="المناسبة", expand=True); ed = ft.TextField(label="YYYY-MM-DD", width=135); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for eid, title, d in conn.execute("SELECT id, title, target_date FROM events"):
                    try: msg = f"{max(0, (datetime.strptime(d, '%Y-%m-%d') - datetime.now()).days + 1)} Days Left"
                    except: msg = "Invalid Date"
                    col.controls.append(glass_box(ft.Row([ft.Column([ft.Text(title, weight=ft.FontWeight.BOLD, color=txt_color()), ft.Text(f"{msg} ({d})", color="#14B8A6")], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=eid: (conn.execute("DELETE FROM events WHERE id=?", (i,)), conn.commit(), load()))]), pad=10))
                page.update()
            def add(e):
                if et.value and ed.value: conn.execute("INSERT INTO events (title, target_date) VALUES (?,?)", (et.value, ed.value)); conn.commit(); et.value = ""; ed.value = ""; load()
            wrap_page(nav_header("Countdown", m_prod), glass_box(ft.Row([et, ed, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#14B8A6", on_click=add)])), col); load()

        # --- القسم 2: المالية ---
        def m_fin():
            items = [
                ("متتبع المصاريف والدخل" if state["lang"]=="ar" else "Expenses & Income", ft.Icons.RECEIPT_LONG, "#10B981", lambda: s_exp("مصروف")),
                ("حاسبة هدف الادخار" if state["lang"]=="ar" else "Savings Calculator", ft.Icons.SAVINGS, "#38BDF8", s_sav),
                ("سجل الديون والأقساط" if state["lang"]=="ar" else "Debts & Loans", ft.Icons.HANDSHAKE, "#F43F5E", s_debt),
                ("حاسبة الزكاة (2.5%)" if state["lang"]=="ar" else "Zakat Calculator", ft.Icons.CALCULATE, "#A855F7", s_zak),
            ]
            wrap_page(nav_header(t("cat_fin"), show_home), *[
                glass_box(ft.ListTile(leading=ft.Icon(ic, color=cl, size=28), title=ft.Text(lb, color=txt_color(), weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=sub_color()), on_click=lambda e, f=fn: f()), pad=4)
                for lb, ic, cl, fn in items
            ])

        def get_balance():
            inc = out = 0.0
            for tp_v, a in conn.execute("SELECT type, amount FROM expenses"):
                if tp_v == "دخل": inc += a
                else: out += a
            return inc - out

        def s_exp(default_type="مصروف"):
            tp = ft.Dropdown(width=105, value=default_type, options=[ft.dropdown.Option("مصروف"), ft.dropdown.Option("دخل")])
            am = ft.TextField(label="المبلغ", width=105, keyboard_type=ft.KeyboardType.NUMBER)
            nt = ft.TextField(label="الوصف", expand=True)
            bal = ft.Text("$0.00", size=24, weight=ft.FontWeight.BOLD, color="#38BDF8")
            col = ft.Column(spacing=8)
            def load():
                col.controls.clear(); inc = out = 0.0
                for eid, tp_v, a, n in conn.execute("SELECT id, type, amount, note FROM expenses ORDER BY id DESC"):
                    if tp_v == "دخل": inc += a
                    else: out += a
                    col.controls.append(glass_box(ft.Row([
                        ft.Icon(ft.Icons.ARROW_UPWARD if tp_v=="دخل" else ft.Icons.ARROW_DOWNWARD, color="#10B981" if tp_v=="دخل" else "#F43F5E"),
                        ft.Column([ft.Text(n or tp_v, weight=ft.FontWeight.BOLD, color=txt_color()), ft.Text(tp_v, size=11, color=sub_color())], expand=True),
                        ft.Text(f"{'+' if tp_v=='دخل' else '-'}{a:.2f}", weight=ft.FontWeight.BOLD, color="#10B981" if tp_v=="دخل" else "#F43F5E"),
                        ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=eid: (conn.execute("DELETE FROM expenses WHERE id=?", (i,)), conn.commit(), load()))
                    ]), pad=8))
                bal.value = f"{t('wallet_bal')}: {inc - out:,.2f}"; page.update()
            def add(e):
                try: val = float(am.value)
                except: notify("Invalid Number"); return
                conn.execute("INSERT INTO expenses (type, category, amount, note) VALUES (?,?,?,?)", (tp.value, "عام", val, nt.value or ""))
                conn.commit(); am.value = ""; nt.value = ""; load()
            wrap_page(nav_header("Expenses", m_fin), glass_box(bal, glow=True), glass_box(ft.Column([ft.Row([tp, am]), ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#38BDF8", on_click=add)])])), col); load()

        def s_sav():
            g = ft.TextField(label="الهدف المالي", keyboard_type=ft.KeyboardType.NUMBER)
            m = ft.TextField(label="الادخار الشهري", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#38BDF8")
            def calc(e):
                try:
                    gv, mv = float(g.value), float(m.value)
                    res.value = f"{gv/mv:.1f} Months" if mv > 0 else "Invalid"
                except: res.value = "Invalid"
                page.update()
            wrap_page(nav_header("Savings", m_fin), glass_box(ft.Column([g, m, ft.ElevatedButton("Calculate", on_click=calc), res])))

        def s_debt():
            ps = ft.TextField(label="الاسم", expand=True)
            kd = ft.Dropdown(width=95, value="لي", options=[ft.dropdown.Option("لي"), ft.dropdown.Option("عليّ")])
            am = ft.TextField(label="المبلغ", width=105, keyboard_type=ft.KeyboardType.NUMBER)
            col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for did, p, k, a in conn.execute("SELECT id, person, kind, amount FROM debts ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Text(f"{p} ({k}): {a}", expand=True, color=txt_color()), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=did: (conn.execute("DELETE FROM debts WHERE id=?", (i,)), conn.commit(), load()))]), pad=8))
                page.update()
            def add(e):
                try: val = float(am.value)
                except: return
                if ps.value: conn.execute("INSERT INTO debts (person, kind, amount, due_date) VALUES (?,?,?,'')", (ps.value, kd.value, val)); conn.commit(); ps.value = ""; am.value = ""; load()
            wrap_page(nav_header("Debts", m_fin), glass_box(ft.Column([ft.Row([ps, kd]), ft.Row([am, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#F43F5E", on_click=add)])])), col); load()

        def s_zak():
            amt = ft.TextField(label="المبلغ المدخر", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#A855F7")
            def calc(e):
                try: res.value = f"Zakat (2.5%): {float(amt.value) * 0.025:.2f}"
                except: res.value = "Invalid"
                page.update()
            wrap_page(nav_header("Zakat", m_fin), glass_box(ft.Column([amt, ft.ElevatedButton("Calculate", on_click=calc), res])))

        # --- القسم 3: الصحة ---
        def m_health():
            items = [
                ("متتبع شرب الماء" if state["lang"]=="ar" else "Water Tracker", ft.Icons.WATER_DROP, "#38BDF8", s_water),
                ("حاسبة كتلة الجسم BMI" if state["lang"]=="ar" else "BMI Calculator", ft.Icons.MONITOR_WEIGHT, "#10B981", s_bmi),
                ("السبحة الإلكترونية" if state["lang"]=="ar" else "Digital Tasbih", ft.Icons.FINGERPRINT, "#A855F7", s_tasbih),
                ("مفكرة الامتنان والمزاج" if state["lang"]=="ar" else "Mood Journal", ft.Icons.BOOK, "#F43F5E", s_journal),
            ]
            wrap_page(nav_header(t("cat_health"), show_home), *[
                glass_box(ft.ListTile(leading=ft.Icon(ic, color=cl, size=28), title=ft.Text(lb, color=txt_color(), weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=sub_color()), on_click=lambda e, f=fn: f()), pad=4)
                for lb, ic, cl, fn in items
            ])

        def s_water():
            st = {"c": 0}
            txt = ft.Text("0 / 8", size=38, weight=ft.FontWeight.BOLD, color="#38BDF8")
            def upd(d): st["c"] = max(0, st["c"] + d); txt.value = f"{st['c']} / 8"; page.update()
            wrap_page(nav_header("Water", m_health), glass_box(ft.Column([txt, ft.Row([ft.ElevatedButton("+1", on_click=lambda e: upd(1)), ft.OutlinedButton("-1", on_click=lambda e: upd(-1))], alignment=ft.MainAxisAlignment.CENTER)], horizontal_alignment=ft.CrossAxisAlignment.CENTER), pad=25, glow=True))

        def s_bmi():
            w = ft.TextField(label="الوزن (kg)", keyboard_type=ft.KeyboardType.NUMBER)
            h = ft.TextField(label="الطول (cm)", keyboard_type=ft.KeyboardType.NUMBER)
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#10B981")
            def calc(e):
                try:
                    bmi = float(w.value) / ((float(h.value)/100)**2)
                    res.value = f"BMI: {bmi:.1f}"
                except: res.value = "Invalid"
                page.update()
            wrap_page(nav_header("BMI", m_health), glass_box(ft.Column([w, h, ft.ElevatedButton("Calculate", on_click=calc), res])))

        def s_tasbih():
            st = {"n": 0}
            btn = ft.ElevatedButton("0", width=160, height=160, on_click=lambda e: (st.update({"n": st["n"]+1}), setattr(btn, "text", str(st["n"])), page.update()))
            wrap_page(nav_header("Tasbih", m_health), glass_box(ft.Column([btn, ft.TextButton("Reset", on_click=lambda e: (st.update({"n": 0}), setattr(btn, "text", "0"), page.update()))], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15), pad=25, glow=True))

        def s_journal():
            md = ft.Dropdown(width=120, value="سعيد", options=[ft.dropdown.Option(x) for x in ["سعيد","هادئ","متعب","قلق"]])
            nt = ft.TextField(label="اكتب خاطرتك...", multiline=True, expand=True)
            col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for jid, d, m, n in conn.execute("SELECT id, entry_date, mood, note FROM journal ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Column([ft.Text(f"{d} - {m}", weight=ft.FontWeight.BOLD, color="#38BDF8"), ft.Text(n, color=txt_color())], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=jid: (conn.execute("DELETE FROM journal WHERE id=?", (i,)), conn.commit(), load()))]), pad=8))
                page.update()
            def add(e):
                if nt.value: conn.execute("INSERT INTO journal (entry_date, mood, note) VALUES (?,?,?)", (date.today().isoformat(), md.value, nt.value)); conn.commit(); nt.value = ""; load()
            wrap_page(nav_header("Journal", m_health), glass_box(ft.Column([md, ft.Row([nt, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#F43F5E", on_click=add)])])), col); load()

        # --- القسم 4: الخرائط والملفات والأمان ---
        def m_tools():
            items = [
                ("خرائط Organic Maps بدون إنترنت" if state["lang"]=="ar" else "Offline Organic Maps", ft.Icons.MAP, "#10B981", s_maps),
                ("قارئ ملفات PDF و Word" if state["lang"]=="ar" else "PDF & Word Reader", ft.Icons.PICTURE_AS_PDF, "#F43F5E", s_docs),
                ("الملاحظات السريعة" if state["lang"]=="ar" else "Quick Notes", ft.Icons.NOTE_ALT, "#F59E0B", s_notes),
                ("قائمة التسوق" if state["lang"]=="ar" else "Shopping List", ft.Icons.SHOPPING_CART, "#38BDF8", s_shop),
                ("خزنة كلمات المرور" if state["lang"]=="ar" else "Password Vault", ft.Icons.PASSWORD, "#A855F7", s_pass),
                ("حاسبة العمر الدقيقة" if state["lang"]=="ar" else "Age Calculator", ft.Icons.CAKE, "#EC4899", s_age),
                ("محول الوحدات" if state["lang"]=="ar" else "Unit Converter", ft.Icons.SWAP_HORIZ, "#06B6D4", s_unit),
                ("صانع رمز QR" if state["lang"]=="ar" else "QR Generator", ft.Icons.QR_CODE, "#14B8A6", s_qr),
                ("الخزنة الخاصة" if state["lang"]=="ar" else "Private Vault", ft.Icons.LOCK, "#6366F1", s_vault),
            ]
            wrap_page(nav_header(t("cat_tools"), show_home), *[
                glass_box(ft.ListTile(leading=ft.Icon(ic, color=cl, size=28), title=ft.Text(lb, color=txt_color(), weight=ft.FontWeight.W_600), trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=sub_color()), on_click=lambda e, f=fn: f()), pad=4)
                for lb, ic, cl, fn in items
            ])

        def s_maps():
            nm = ft.TextField(label="اسم المكان", expand=True)
            lt = ft.TextField(label="Latitude", width=115)
            ln = ft.TextField(label="Longitude", width=115)
            col = ft.Column(spacing=8)
            def open_geo(lat_v, lon_v, label_v):
                q = urllib.parse.quote(label_v or "Location")
                page.launch_url(f"geo:{lat_v},{lon_v}?q={lat_v},{lon_v}({q})")
            def load():
                col.controls.clear()
                for pid, n, la, lo in conn.execute("SELECT id, name, lat, lon FROM places ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([
                        ft.Icon(ft.Icons.LOCATION_ON, color="#10B981"),
                        ft.Column([ft.Text(n, weight=ft.FontWeight.BOLD, color=txt_color()), ft.Text(f"{la}, {lo}", size=11, color=sub_color())], expand=True),
                        ft.ElevatedButton("Map", on_click=lambda e, a=la, b=lo, c=n: open_geo(a, b, c)),
                        ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=pid: (conn.execute("DELETE FROM places WHERE id=?", (i,)), conn.commit(), load()))
                    ]), pad=8))
                page.update()
            def add(e):
                if nm.value and lt.value and ln.value:
                    conn.execute("INSERT INTO places (name, lat, lon) VALUES (?,?,?)", (nm.value.strip(), lt.value.strip(), ln.value.strip()))
                    conn.commit(); nm.value = lt.value = ln.value = ""; load()
            wrap_page(
                nav_header("Organic Maps", m_tools),
                glass_box(ft.Column([
                    ft.ElevatedButton("Open Organic Maps App", icon=ft.Icons.EXPLORE, on_click=lambda e: page.launch_url("geo:0,0?q=")),
                    nm, ft.Row([lt, ln, ft.IconButton(ft.Icons.ADD_LOCATION_ALT, icon_size=34, icon_color="#10B981", on_click=add)])
                ])), col
            ); load()

        def s_docs():
            wrap_page(
                nav_header("PDF & Word", m_tools),
                glass_box(ft.Column([
                    ft.Row([
                        ft.ElevatedButton("Pick PDF / Word", icon=ft.Icons.UPLOAD_FILE, on_click=lambda e: doc_picker.pick_files(allowed_extensions=["pdf", "docx", "txt"])),
                        ft.OutlinedButton("External Open", icon=ft.Icons.OPEN_IN_NEW, on_click=lambda e: page.launch_url(f"file://{last_doc_path['p']}") if last_doc_path["p"] else notify("Pick a file first"))
                    ], wrap=True),
                    doc_title, ft.Divider(), doc_display
                ]))
            )

        def s_notes():
            ti = ft.TextField(label="العنوان"); ct = ft.TextField(label="المحتوى", multiline=True); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for nid, title, c in conn.execute("SELECT id, title, content FROM notes ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Column([ft.Text(title, weight=ft.FontWeight.BOLD, color="#38BDF8"), ft.Text(c, color=txt_color())], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=nid: (conn.execute("DELETE FROM notes WHERE id=?", (i,)), conn.commit(), load()))]), pad=8))
                page.update()
            def add(e):
                if ti.value or ct.value: conn.execute("INSERT INTO notes (title, content) VALUES (?,?)", (ti.value or "Note", ct.value or "")); conn.commit(); ti.value = ct.value = ""; load()
            wrap_page(nav_header("Notes", m_tools), glass_box(ft.Column([ti, ct, ft.ElevatedButton("Save", on_click=add)])), col); load()

        def s_shop():
            it = ft.TextField(label="الغرض...", expand=True); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for sid, item, b in conn.execute("SELECT id, item, bought FROM shopping ORDER BY bought ASC, id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Checkbox(label=item, value=bool(b), expand=True, on_change=lambda e, i=sid: (conn.execute("UPDATE shopping SET bought=? WHERE id=?", (1 if e.control.value else 0, i)), conn.commit(), load())), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=sid: (conn.execute("DELETE FROM shopping WHERE id=?", (i,)), conn.commit(), load()))]), pad=6))
                page.update()
            def add(e):
                if it.value: conn.execute("INSERT INTO shopping (item, price, bought) VALUES (?,0,0)", (it.value,)); conn.commit(); it.value = ""; load()
            wrap_page(nav_header("Shopping", m_tools), glass_box(ft.Row([it, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=36, icon_color="#38BDF8", on_click=add)])), col); load()

        def s_pass():
            st = ft.TextField(label="الموقع"); us = ft.TextField(label="المستخدم"); pw = ft.TextField(label="كلمة المرور", expand=True); col = ft.Column(spacing=8)
            def gen(e): pw.value = "".join(random.choices(string.ascii_letters + string.digits + "!@#$", k=12)); page.update()
            def load():
                col.controls.clear()
                for pid, s, u, p in conn.execute("SELECT id, site, username, pass_val FROM passwords ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Column([ft.Text(f"{s} ({u})", weight=ft.FontWeight.BOLD, color="#38BDF8"), ft.Text(p, selectable=True, color=txt_color())], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=pid: (conn.execute("DELETE FROM passwords WHERE id=?", (i,)), conn.commit(), load()))]), pad=8))
                page.update()
            def add(e):
                if st.value and pw.value: conn.execute("INSERT INTO passwords (site, username, pass_val) VALUES (?,?,?)", (st.value, us.value or "", pw.value)); conn.commit(); st.value = us.value = pw.value = ""; load()
            wrap_page(nav_header("Passwords", m_tools), glass_box(ft.Column([st, us, ft.Row([pw, ft.OutlinedButton("Generate", on_click=gen)]), ft.ElevatedButton("Save", on_click=add)])), col); load()

        def s_age():
            bd = ft.TextField(label="YYYY-MM-DD"); res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#38BDF8")
            def calc(e):
                try:
                    days = (date.today() - datetime.strptime(bd.value.strip(), "%Y-%m-%d").date()).days
                    res.value = f"{days // 365} Years, {(days % 365) // 30} Months ({days} Days)"
                except: res.value = "1995-05-20"
                page.update()
            wrap_page(nav_header("Age", m_tools), glass_box(ft.Column([bd, ft.ElevatedButton("Calculate", on_click=calc), res])))

        def s_unit():
            v = ft.TextField(label="Value", keyboard_type=ft.KeyboardType.NUMBER)
            tp = ft.Dropdown(value="cm -> inch", options=[ft.dropdown.Option(x) for x in ["cm -> inch", "inch -> cm", "kg -> lb", "lb -> kg"]])
            res = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="#38BDF8")
            def conv(e):
                try:
                    x = float(v.value)
                    r = x/2.54 if tp.value=="cm -> inch" else (x*2.54 if tp.value=="inch -> cm" else (x*2.20462 if tp.value=="kg -> lb" else x/2.20462))
                    res.value = f"{r:.2f}"
                except: res.value = "Invalid"
                page.update()
            wrap_page(nav_header("Units", m_tools), glass_box(ft.Column([v, tp, ft.ElevatedButton("Convert", on_click=conv), res])))

        def s_qr():
            tx = ft.TextField(label="Text or URL")
            img = ft.Image(src="icon.png", width=180, height=180, visible=False)
            def make(e):
                if tx.value:
                    img.src = f"https://api.qrserver.com/v1/create-qr-code/?size=200x200&data={urllib.parse.quote(tx.value)}"
                    img.visible = True; page.update()
            wrap_page(nav_header("QR Code", m_tools), glass_box(ft.Column([tx, ft.ElevatedButton("Create QR", on_click=make), img], horizontal_alignment=ft.CrossAxisAlignment.CENTER)))

        def s_vault():
            ti = ft.TextField(label="Title"); ct = ft.TextField(label="Secret", multiline=True); col = ft.Column(spacing=8)
            def load():
                col.controls.clear()
                for vid, title, b in conn.execute("SELECT id, title, img_b64 FROM vault_photos ORDER BY id DESC"):
                    col.controls.append(glass_box(ft.Row([ft.Column([ft.Text(title, weight=ft.FontWeight.BOLD, color="#38BDF8"), ft.Text(b, selectable=True, color=txt_color())], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="#EF4444", on_click=lambda e, i=vid: (conn.execute("DELETE FROM vault_photos WHERE id=?", (i,)), conn.commit(), load()))]), pad=8))
                page.update()
            def add(e):
                if ti.value and ct.value: conn.execute("INSERT INTO vault_photos (title, img_b64) VALUES (?,?)", (ti.value, ct.value)); conn.commit(); ti.value = ct.value = ""; load()
            wrap_page(nav_header("Vault", m_tools), glass_box(ft.Column([ti, ct, ft.ElevatedButton("Save", on_click=add)])), col); load()

        # --- الواجهة الرئيسية المطابقة للصورة (Cyber-Blue Glow UI) ---
        def switch_lang(e):
            state["lang"] = "en" if state["lang"] == "ar" else "ar"
            put_set("lang", state["lang"])
            apply_theme()
            show_home()

        def set_theme_mode(tm_name):
            state["theme"] = tm_name
            put_set("theme", tm_name)
            apply_theme()
            show_home()

        def show_home():
            top_bar = ft.Row([
                ft.Container(
                    border_radius=24, border=ft.border.all(2, "#38BDF8"),
                    content=ft.Image(src="icon.png", width=44, height=44, fit=ft.ImageFit.COVER, border_radius=22)
                ),
                ft.Column([
                    ft.Text(f"Hello, {info.get('client_name', 'Client')}" if state["lang"]=="en" else f"أهلاً، {info.get('client_name', 'عميلنا')}", size=12, color=sub_color()),
                    ft.Text(t("welcome_back"), size=15, weight=ft.FontWeight.BOLD, color=txt_color())
                ], spacing=1, expand=True),
                ft.Container(
                    bgcolor=card_bg(), border_radius=12, padding=ft.padding.symmetric(horizontal=10, vertical=6),
                    border=ft.border.all(1, ft.Colors.with_opacity(0.3, "#38BDF8")),
                    on_click=switch_lang,
                    content=ft.Text("EN" if state["lang"]=="ar" else "عربي", size=12, weight=ft.FontWeight.BOLD, color="#38BDF8")
                ),
                ft.IconButton(icon=ft.Icons.WALLPAPER, icon_color="#38BDF8", tooltip=t("bg_btn"), on_click=lambda e: bg_picker.pick_files(file_type=ft.FilePickerFileType.IMAGE)),
            ])

            bal_val = get_balance()
            glow_ring = ft.Container(
                width=210, height=210, border_radius=105,
                alignment=ft.alignment.center,
                gradient=ft.RadialGradient(
                    colors=["#070B14", "#0C1E3E", "#1D4ED8"] if is_dark() else ["#FFFFFF", "#E0F2FE", "#38BDF8"]
                ),
                border=ft.border.all(3, "#38BDF8"),
                shadow=ft.BoxShadow(blur_radius=35, spread_radius=4, color=ft.Colors.with_opacity(0.65, "#2563EB")),
                content=ft.Column([
                    ft.Text(f"${bal_val:,.0f}", size=34, weight=ft.FontWeight.BOLD, color=txt_color()),
                    ft.Text(t("wallet_bal"), size=12, color="#93C5FD" if is_dark() else "#0284C7")
                ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)
            )

            add_glass_btn = ft.Container(
                width=92, height=74, border_radius=18,
                bgcolor=card_bg(),
                border=ft.border.all(1, ft.Colors.with_opacity(0.35, "#38BDF8")),
                on_click=lambda e: s_exp("مصروف"),
                content=ft.Column([
                    ft.Icon(ft.Icons.ADD, color=txt_color(), size=26),
                    ft.Text(t("add_tx"), size=12, color=txt_color())
                ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)
            )

            action_pills = ft.Row([
                ft.Container(
                    expand=True, height=48, border_radius=14, bgcolor=card_bg(),
                    border=ft.border.all(1, ft.Colors.with_opacity(0.2, "#38BDF8")),
                    alignment=ft.alignment.center, on_click=lambda e: s_exp("مصروف"),
                    content=ft.Row([ft.Icon(ft.Icons.ARROW_UPWARD, size=16, color="#F43F5E"), ft.Text(t("send_exp"), color=txt_color(), weight=ft.FontWeight.W_600)], alignment=ft.MainAxisAlignment.CENTER)
                ),
                ft.Container(
                    expand=True, height=48, border_radius=14, bgcolor=card_bg(),
                    border=ft.border.all(1, ft.Colors.with_opacity(0.2, "#38BDF8")),
                    alignment=ft.alignment.center, on_click=lambda e: s_exp("دخل"),
                    content=ft.Row([ft.Icon(ft.Icons.ARROW_DOWNWARD, size=16, color="#10B981"), ft.Text(t("recv_inc"), color=txt_color(), weight=ft.FontWeight.W_600)], alignment=ft.MainAxisAlignment.CENTER)
                )
            ], spacing=12)

            def service_tile(title, sub, ic, accent, fn):
                return ft.Container(
                    expand=True, height=130, padding=14, border_radius=20,
                    bgcolor=card_bg(),
                    border=ft.border.all(1, ft.Colors.with_opacity(0.25, accent)),
                    shadow=ft.BoxShadow(blur_radius=14, color=ft.Colors.with_opacity(0.15, accent)),
                    on_click=lambda e: fn(),
                    content=ft.Column([
                        ft.Container(
                            width=44, height=44, border_radius=13,
                            bgcolor=ft.Colors.with_opacity(0.18, accent),
                            content=ft.Icon(ic, size=26, color=accent)
                        ),
                        ft.Column([
                            ft.Text(title, size=14, weight=ft.FontWeight.BOLD, color=txt_color()),
                            ft.Text(sub, size=11, color=sub_color())
                        ], spacing=1)
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
                )

            theme_dots = ft.Row([
                ft.Container(width=24, height=24, border_radius=12, bgcolor="#05070D", border=ft.border.all(2, "#38BDF8"), on_click=lambda e: set_theme_mode("cyber")),
                ft.Container(width=24, height=24, border_radius=12, bgcolor="#0A192F", border=ft.border.all(2, "#60A5FA"), on_click=lambda e: set_theme_mode("navy")),
                ft.Container(width=24, height=24, border_radius=12, bgcolor="#F8FAFC", border=ft.border.all(2, "#94A3B8"), on_click=lambda e: set_theme_mode("light")),
                ft.TextButton(t("clr_bg"), on_click=lambda e: (state.update({"bg": ""}), put_set("bg_path", ""), show_home())) if state["bg"] else ft.Container(),
                ft.TextButton(t("ch_pw"), on_click=lambda e: show_setup(True))
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10)

            wrap_page(
                top_bar,
                ft.Column([glow_ring, add_glass_btn], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                action_pills,
                ft.Row([
                    service_tile(t("cat_time"), t("cat_time_s"), ft.Icons.ACCESS_TIME_FILLED, "#38BDF8", m_prod),
                    service_tile(t("cat_fin"), t("cat_fin_s"), ft.Icons.ACCOUNT_BALANCE_WALLET, "#10B981", m_fin),
                ], spacing=12),
                ft.Row([
                    service_tile(t("cat_health"), t("cat_health_s"), ft.Icons.FAVORITE, "#F43F5E", m_health),
                    service_tile(t("cat_tools"), t("cat_tools_s"), ft.Icons.EXPLORE, "#A855F7", m_tools),
                ], spacing=12),
                theme_dots
            )

        # --- شاشة الدخول الكاملة (Full Screen + Face ID / Quick Unlock) ---
        def fullscreen_auth(controls):
            page.clean()
            page.padding = 0
            page.scroll = None
            bg = ft.Image(src="icon.png", fit=ft.ImageFit.COVER, expand=True)
            dark_tint = ft.Container(expand=True, bgcolor=ft.Colors.with_opacity(0.45, "#05070D"))
            box = ft.Container(
                content=ft.Column(controls, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12, tight=True),
                bgcolor=ft.Colors.with_opacity(0.82, "#0B1120"),
                border=ft.border.all(1.5, ft.Colors.with_opacity(0.5, "#38BDF8")),
                padding=24, margin=20, border_radius=24
            )
            page.add(ft.Stack([bg, dark_tint, ft.Container(content=box, alignment=ft.alignment.center, expand=True)], expand=True))

        def show_setup(reset=False):
            p1 = ft.TextField(label=t("new_pw"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER, color="white")
            p2 = ft.TextField(label=t("conf_pw"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER, color="white")
            q_sw = ft.Switch(label=t("quick_sw"), value=(state["quick"] == "1"))
            err = ft.Text("", color="#F87171")
            def save(e):
                if not p1.value or len(p1.value) < 4:
                    err.value = "4+ chars"; page.update(); return
                if p1.value != p2.value:
                    err.value = "Mismatch"; page.update(); return
                conn.execute("INSERT OR REPLACE INTO security (id, password_hash) VALUES (1, ?)", (hash_pw(p1.value),))
                conn.commit()
                state["quick"] = "1" if q_sw.value else "0"
                put_set("quick_unlock", state["quick"])
                show_home()
            fullscreen_auth([
                ft.Text(t("set_pw_t") if reset else info.get("app_title", "Personal App"), size=22, weight=ft.FontWeight.BOLD, color="white"),
                p1, p2, q_sw, err,
                ft.ElevatedButton(t("save_btn"), bgcolor="#2563EB", color="white", on_click=save, width=230, height=46)
            ])

        def show_login(saved_h):
            pw = ft.TextField(label=t("pw_lbl"), password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER, color="white")
            err = ft.Text("", color="#F87171")
            def login(e):
                if pw.value and hash_pw(pw.value) == saved_h:
                    show_home()
                else:
                    err.value = "Wrong Password"; page.update()
            items = [
                ft.Row([
                    ft.Text(info.get("app_title", "Personal App"), size=20, weight=ft.FontWeight.BOLD, color="white", expand=True),
                    ft.TextButton("EN" if state["lang"]=="ar" else "عربي", on_click=lambda e: (state.update({"lang": "en" if state["lang"]=="ar" else "ar"}), put_set("lang", state["lang"]), apply_theme(), show_login(saved_h)))
                ]),
                pw, err,
                ft.ElevatedButton(t("open_btn"), bgcolor="#2563EB", color="white", on_click=login, width=230, height=46)
            ]
            if state["quick"] == "1":
                items.append(ft.OutlinedButton(t("quick_btn"), icon=ft.Icons.FACE, on_click=lambda e: show_home(), width=230, height=44))
            fullscreen_auth(items)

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
            ft.Text(traceback.format_exc(), color="black", size=12, selectable=True)
        )

ft.app(main)
