import flet as ft
import asyncio, random, string, base64
from datetime import datetime, date

def build_screens(page, conn, notify, nav_header, wrap_page, show_home):
    # ==========================================
    # --- القسم 1: إدارة الوقت والمهام (6 أدوات) ---
    # ==========================================
    def menu_prod():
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
            if t_in.value.strip():
                conn.execute("INSERT INTO tasks (title, priority) VALUES (?,?)", (t_in.value.strip(), p_dd.value))
                conn.commit(); t_in.value = ""; load()
        wrap_page(nav_header("قائمة المهام", menu_prod), ft.Row([t_in, p_dd, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

    def s_pomo():
        st = {"sec": 1500, "run": False}
        txt = ft.Text("25:00", size=48, weight=ft.FontWeight.BOLD, color="#1E88E5")
        async def tick():
            while st["run"] and st["sec"] > 0:
                await asyncio.sleep(1)
                if not st["run"]: break
                st["sec"] -= 1; m, s = divmod(st["sec"], 60); txt.value = f"{m:02d}:{s:02d}"; page.update()
            if st["sec"] == 0 and st["run"]: st["run"] = False; notify("انتهى الوقت! 👏")
        wrap_page(nav_header("مؤقت بومودورو", lambda: (st.update({"run": False}), menu_prod())), ft.Column([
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
            if ac.value.strip(): conn.execute("INSERT INTO schedule (day, time_slot, activity) VALUES (?,?,?)", (d_dd.value, tm.value, ac.value)); conn.commit(); ac.value = ""; load()
        wrap_page(nav_header("الجدول الأسبوعي", menu_prod), ft.Row([d_dd, tm]), ft.Row([ac, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

    def s_rem():
        rt = ft.TextField(label="الدواء/الموعد", expand=True); rh = ft.TextField(label="الساعة", width=110); col = ft.Column(spacing=6)
        def load():
            col.controls.clear()
            for rid, t, h in conn.execute("SELECT id, title, reminder_time FROM tasks WHERE reminder_time IS NOT NULL ORDER BY id DESC"):
                col.controls.append(ft.Container(bgcolor="#FFF3E0", padding=8, border_radius=8, content=ft.Row([ft.Icon(ft.Icons.ALARM, color="#FB8C00"), ft.Text(f"{t} - {h}", expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=rid: (conn.execute("DELETE FROM tasks WHERE id=?", (i,)), conn.commit(), load()))])))
            page.update()
        def add(e):
            if rt.value.strip(): conn.execute("INSERT INTO tasks (title, priority, reminder_time) VALUES (?,'عاجل',?)", (rt.value, rh.value)); conn.commit(); rt.value = ""; rh.value = ""; notify("تم الحفظ ⏰"); load()
        wrap_page(nav_header("تذكير الأدوية", menu_prod), ft.Row([rt, rh, ft.IconButton(ft.Icons.ADD_ALARM, icon_size=35, on_click=add)]), ft.Divider(), col); load()

    def s_habit():
        hi = ft.TextField(label="عادة جديدة...", expand=True); col = ft.Column(spacing=8); td = date.today().isoformat()
        def load():
            col.controls.clear()
            for hid, nm, st, ld in conn.execute("SELECT id, name, streak, last_done FROM habits"):
                done = (ld == td)
                col.controls.append(ft.Container(bgcolor="#F3E5F5", padding=10, border_radius=10, content=ft.Row([
                    ft.Column([ft.Text(nm, weight=ft.FontWeight.BOLD), ft.Text(f"🔥 {st} أيام", size=12)], expand=True),
                    ft.ElevatedButton("تم ✅" if done else "إنجاز", disabled=done, on_click=lambda e, i=hid, s=st: (conn.execute("UPDATE habits SET streak=?, last_done=? WHERE id=?", (s+1, td, i)), conn.commit(), load())),
                    ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=hid: (conn.execute("DELETE FROM habits WHERE id=?", (i,)), conn.commit(), load()))
                ])))
            page.update()
        def add(e):
            if hi.value.strip(): conn.execute("INSERT INTO habits (name, streak, last_done) VALUES (?,0,'')", (hi.value.strip(),)); conn.commit(); hi.value = ""; load()
        wrap_page(nav_header("متتبع العادات", menu_prod), ft.Row([hi, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

    def s_count():
        et = ft.TextField(label="المناسبة", expand=True); ed = ft.TextField(label="YYYY-MM-DD", width=135); col = ft.Column(spacing=8)
        def load():
            col.controls.clear()
            for eid, t, d in conn.execute("SELECT id, title, target_date FROM events"):
                try: msg = f"متبقي {max(0, (datetime.strptime(d, '%Y-%m-%d') - datetime.now()).days + 1)} يوم"
                except: msg = "تاريخ غير صالح"
                col.controls.append(ft.Container(bgcolor="#E0F2F1", padding=10, border_radius=10, content=ft.Row([ft.Column([ft.Text(t, weight=ft.FontWeight.BOLD), ft.Text(f"{msg} ({d})", color="#00897B")], expand=True), ft.IconButton(ft.Icons.DELETE, icon_color="red", on_click=lambda e, i=eid: (conn.execute("DELETE FROM events WHERE id=?", (i,)), conn.commit(), load()))])))
            page.update()
        def add(e):
            if et.value.strip() and ed.value.strip(): conn.execute("INSERT INTO events (title, target_date) VALUES (?,?)", (et.value, ed.value)); conn.commit(); et.value = ""; ed.value = ""; load()
        wrap_page(nav_header("العد التنازلي", menu_prod), ft.Row([et, ed, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_size=35, on_click=add)]), ft.Divider(), col); load()

    # ==========================================
    # --- القسم 2: الإدارة المالية (4 أدوات) ---
    # ==========================================
    def menu_fin():
        # The repository currently ends while this section is being built.
        # Keep the app usable until the remaining finance screens are added.
        wrap_page(
            nav_header("2. الإدارة المالية والشخصية", show_home),
            ft.Divider(),
            ft.Text("قسم الإدارة المالية قيد التجهيز", size=18, weight=ft.FontWeight.BOLD),
            ft.Text("يمكنك استخدام أدوات الوقت والمهام من الشاشة الرئيسية.", text_align=ft.TextAlign.CENTER),
        )

    def menu_health():
        wrap_page(
            nav_header("3. الصحة ونمط الحياة", show_home),
            ft.Divider(),
            ft.Text("قسم الصحة ونمط الحياة قيد التجهيز", size=18, weight=ft.FontWeight.BOLD),
            ft.Text("ستتوفر أدوات هذا القسم في إصدار لاحق.", text_align=ft.TextAlign.CENTER),
        )

    def menu_tools():
        wrap_page(
            nav_header("4. الأدوات السريعة والأمان", show_home),
            ft.Divider(),
            ft.Text("قسم الأدوات السريعة والأمان قيد التجهيز", size=18, weight=ft.FontWeight.BOLD),
            ft.Text("ستتوفر أدوات هذا القسم في إصدار لاحق.", text_align=ft.TextAlign.CENTER),
        )

    return menu_prod, menu_fin, menu_health, menu_tools
