import sys, types, os, traceback, csv
from datetime import datetime, date

if "certifi" not in sys.modules:
    _c = types.ModuleType("certifi")
    _c.where = lambda: ""
    sys.modules["certifi"] = _c

import flet as ft
from db import init_db, load_info, get_setting, set_setting, hash_pw, get_storage_dir, get_device_code, check_activation, rebuild_rooms
from ui_rooms import open_room_screen

def main(page: ft.Page):
    try:
        conn = init_db()
        info = load_info()
        state = {"theme": get_setting(conn, "theme", "navy"), "active_emp": None, "filter": "all"}

        def apply_page_props():
            page.title = str(get_setting(conn, "hotel_name", info.get("hotel_name", "إدارة الفندق")))
            page.rtl = True
            page.theme_mode = ft.ThemeMode.LIGHT if state.get("theme") == "light" else ft.ThemeMode.DARK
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
            if state.get("theme") == "light":
                return {"bg": "#F1F5F9", "card": "#FFFFFF", "border": "#CBD5E1", "text": "#0F172A", "sub": "#475569", "accent": "#2563EB"}
            return {"bg": "#081226", "card": "#101E38", "border": "#1E3A6E", "text": "#F8FAFC", "sub": "#94A3B8", "accent": "#38BDF8"}

        def render_screen(controls):
            p = palette()
            page.clean()
            page.padding = 14
            page.bgcolor = p.get("bg")
            page.add(ft.Column(controls, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True))
            page.update()

        def nav_header(title, back_fn):
            p = palette()
            return ft.Row([
                ft.IconButton(icon=ft.icons.ARROW_BACK, icon_color=p.get("text"), on_click=lambda e: back_fn()),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=p.get("text"), expand=True)
            ])

        def show_activation():
            p = palette()
            dev_code = get_device_code(conn)
            key_tf = ft.TextField(label="أدخل كود التفعيل", text_align=ft.TextAlign.CENTER)

            def do_activate(e):
                if check_activation(conn, key_tf.value):
                    notify("تم تفعيل النسخة بنجاح!")
                    show_login()
                else:
                    notify("كود التفعيل غير صحيح!")

            render_screen([
                ft.Container(height=30),
                ft.Icon(ft.icons.LOCK_OUTLINE, size=64, color=p.get("accent")),
                ft.Text("تفعيل نظام إدارة الفندق", size=22, weight=ft.FontWeight.BOLD, color=p.get("text"), text_align=ft.TextAlign.CENTER),
                ft.Container(padding=16, bgcolor=p.get("card"), border_radius=12, border=ft.border.all(1, p.get("border")),
                    content=ft.Column([
                        ft.Text("كود الجهاز الخاص بك:", color=p.get("sub")),
                        ft.Row([
                            ft.Text(dev_code, size=24, weight=ft.FontWeight.BOLD, color=p.get("accent")),
                            ft.IconButton(ft.icons.COPY, icon_color=p.get("accent"), on_click=lambda e: copy_text("كود الجهاز", dev_code))
                        ], alignment=ft.MainAxisAlignment.CENTER),
                        key_tf,
                        ft.ElevatedButton("تفعيل الآن", icon=ft.icons.VERIFIED, on_click=do_activate, width=300, height=45)
                    ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
            ])
        def show_login():
            p = palette()
            emps = conn.execute("SELECT id, name, pin_hash FROM employees").fetchall()
            first_emp = next(iter(emps), (1, "موظف", hash_pw("1111")))
            sel = {"data": first_emp}
            pin_tf = ft.TextField(label="الرقم السري (PIN)", password=True, can_reveal_password=True, keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER)
            emp_dd = ft.Dropdown(label="اختر الموظف", value=str(first_emp),
                options=[ft.dropdown.Option(str(e), e) for e in emps],
                on_change=lambda e: sel.update({"data": next(x for x in emps if str(x) == e.control.value)}))

            def do_login(e):
                if hash_pw((pin_tf.value or "").strip()) == sel.get("data"):
                    state.update({"active_emp": sel.get("data")})
                    show_home()
                else:
                    notify("الرقم السري غير صحيح!")

            render_screen([
                ft.Container(height=30),
                ft.Icon(ft.icons.APARTMENT, size=64, color=p.get("accent")),
                ft.Text(get_setting(conn, "hotel_name", info.get("hotel_name", "إدارة الفندق")), size=24, weight=ft.FontWeight.BOLD, color=p.get("text"), text_align=ft.TextAlign.CENTER),
                ft.Container(padding=16, bgcolor=p.get("card"), border_radius=12, border=ft.border.all(1, p.get("border")),
                    content=ft.Column([emp_dd, pin_tf, ft.ElevatedButton("دخول", icon=ft.icons.LOGIN, on_click=do_login, width=300, height=45)], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
            ])

        def show_home():
            p = palette()
            rows = conn.execute("SELECT room_no, room_type, status, guest_name FROM rooms ORDER BY room_no").fetchall()
            filtered = [r for r in rows if state.get("filter") == "all" or r == state.get("filter")]
            grid = ft.GridView(runs_count=3, max_extent=130, child_aspect_ratio=1.05, spacing=8, run_spacing=8)
            for r_no, r_type, st, g_name in filtered:
                bg_c = "#D97706" if st == "cleaning" else (("#2563EB" if r_type == "permanent" else "#DC2626") if st == "occupied" else "#16A34A")
                lbl = "تنظيف" if st == "cleaning" else (("دائم" if r_type == "permanent" else "مشغولة") if st == "occupied" else "شاغرة")
                grid.controls.append(ft.Container(bgcolor=bg_c, border_radius=10, padding=8,
                    on_click=lambda e, num=r_no: open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, num),
                    content=ft.Column([
                        ft.Text(f"غرفة {r_no}", size=16, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                        ft.Text(lbl, size=11, color="#F8FAFC"),
                        ft.Text((g_name or "-")[:12], size=11, color="#E2E8F0", max_lines=1)
                    ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)))

            def set_f(f):
                state.update({"filter": f})
                show_home()

            def toggle_theme(e):
                new_t = "light" if state.get("theme") == "navy" else "navy"
                state.update({"theme": new_t})
                set_setting(conn, "theme", new_t)
                apply_page_props()
                show_home()

            render_screen([
                ft.Row([ft.Text(f"مرحباً، {state.get('active_emp')}", size=16, weight=ft.FontWeight.BOLD, color=p.get("text"), expand=True),
                        ft.IconButton(ft.icons.BRIGHTNESS_6, icon_color=p.get("accent"), on_click=toggle_theme),
                        ft.IconButton(ft.icons.LOGOUT, icon_color="#EF4444", on_click=lambda e: show_login())]),
                ft.Row([ft.ElevatedButton("الكاشير", icon=ft.icons.POINT_OF_SALE, on_click=lambda e: show_cashier(), expand=True),
                        ft.ElevatedButton("السجل الحكومي", icon=ft.icons.ASSIGNMENT_IND, on_click=lambda e: show_gov_logs(), expand=True)], spacing=8),
                ft.Row([ft.ElevatedButton("الإعدادات", icon=ft.icons.SETTINGS, on_click=lambda e: show_settings(), expand=True),
                        ft.ElevatedButton("تصدير CSV", icon=ft.icons.DOWNLOAD, on_click=lambda e: export_csv(), expand=True)], spacing=8),
                ft.Row([ft.TextButton("الكل", on_click=lambda e: set_f("all")), ft.TextButton("شاغرة", on_click=lambda e: set_f("vacant")),
                        ft.TextButton("مشغولة", on_click=lambda e: set_f("occupied")), ft.TextButton("تنظيف", on_click=lambda e: set_f("cleaning"))], alignment=ft.MainAxisAlignment.SPACE_AROUND),
                grid
            ])

        def show_cashier():
            p = palette()
            last_ho = conn.execute("SELECT created_at FROM handovers ORDER BY id DESC LIMIT 1").fetchone()
            since = next(iter(last_ho), "2000-01-01 00:00") if last_ho else "2000-01-01 00:00"
            inc = next(iter(conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at > ?", (since,)).fetchone()), 0)
            exp = next(iter(conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at > ?", (since,)).fetchone()), 0)
            net = inc - exp
            exp_amt = ft.TextField(label="قيمة المصروف", keyboard_type=ft.KeyboardType.NUMBER)
            exp_note = ft.TextField(label="بيان المصروف")

            def add_exp(e):
                try: val = float(exp_amt.value or 0)
                except ValueError: return notify("أدخل مبلغاً صحيحاً")
                if val <= 0: return
                conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                    (state.get("active_emp"), "expense", val, 0, (exp_note.value or "").strip() or "مصروف عام", datetime.now().strftime("%Y-%m-%d %H:%M")))
                conn.commit(); notify("تم تسجيل المصروف"); show_cashier()

            def handover(e):
                conn.execute("INSERT INTO handovers (from_emp, cash_amount, note, created_at) VALUES (?,?,?,?)",
                    (state.get("active_emp"), net, f"تسليم وردية {net}", datetime.now().strftime("%Y-%m-%d %H:%M")))
                conn.commit(); notify("تم تسليم الوردية"); show_home()

            txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 15").fetchall()
            tx_list = [ft.Container(padding=8, bgcolor=p.get("card"), border_radius=8, content=ft.Text(f"{'➕' if t=='income' else '➖'} {t} ج.م | {t} ({t})", color="#22C55E" if t=="income" else "#F87171", size=12)) for t in txs]
            render_screen([
                nav_header("الكاشير", show_home),
                ft.Container(padding=14, bgcolor=p.get("card"), border_radius=10, content=ft.Column([
                    ft.Text(f"التحصيل: {inc} ج.م", color="#22C55E", size=16, weight=ft.FontWeight.BOLD),
                    ft.Text(f"المصروفات: {exp} ج.م", color="#F87171", size=16, weight=ft.FontWeight.BOLD),
                    ft.Divider(),
                    ft.Text(f"الصافي بالصندوق: {net} ج.م", color=p.get("accent"), size=18, weight=ft.FontWeight.BOLD)
                ])),
                exp_amt, exp_note,
                ft.Row([ft.ElevatedButton("تسجيل مصروف", on_click=add_exp, expand=True), ft.ElevatedButton("تسليم الوردية", bgcolor="#2563EB", color="#FFFFFF", on_click=handover, expand=True)], spacing=8),
                *tx_list
            ])

        def show_gov_logs():
            p = palette()
            logs = conn.execute("SELECT room_no, guest_name, national_id, governorate, check_in_date FROM gov_logs ORDER BY id DESC LIMIT 30").fetchall()
            items = [ft.Container(padding=10, bgcolor=p.get("card"), border_radius=8, content=ft.Row([
                ft.Column([ft.Text(f"غرفة {l} - {l}", weight=ft.FontWeight.BOLD, color=p.get("text")), ft.Text(f"قومي: {l} | {l} | {l}", size=12, color=p.get("sub"))], expand=True),
                ft.IconButton(ft.icons.COPY, icon_color=p.get("accent"), on_click=lambda e, nid=l: copy_text("الرقم القومي", nid))
            ])) for l in logs]
            render_screen([nav_header("السجل الحكومي", show_home), *(items if items else [ft.Text("لا توجد سجلات", color=p.get("sub"))])])


        def show_settings():
            h_tf = ft.TextField(label="اسم الفندق", value=get_setting(conn, "hotel_name", info.get("hotel_name", "")))
            tot_tf = ft.TextField(label="إجمالي عدد الغرف", value=str(get_setting(conn, "total_rooms", info.get("total_rooms", 38))), keyboard_type=ft.KeyboardType.NUMBER)
            perm_tf = ft.TextField(label="عدد الغرف الدائمة", value=str(get_setting(conn, "permanent_rooms", info.get("permanent_rooms", 20))), keyboard_type=ft.KeyboardType.NUMBER)
            g_tf = ft.TextField(label="رابط البوابة الحكومية", value=get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "")))
            w_tf = ft.TextField(label="رقم الواتساب", value=get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", "")))
            a_tf = ft.TextField(label="مفتاح OCR API", value=get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
            emps = conn.execute("SELECT id, name FROM employees ORDER BY id").fetchall()
            it_e = iter(emps)
            emp1 = next(it_e, (1, ""))
            emp2 = next(it_e, (2, ""))
            e1 = ft.TextField(label="الموظف الأول", value=emp1)
            p1 = ft.TextField(label="رقم سري جديد 1", password=True)
            e2 = ft.TextField(label="الموظف الثاني", value=emp2)
            p2 = ft.TextField(label="رقم سري جديد 2", password=True)

         def save_set(e):
                set_setting(conn, "hotel_name", (h_tf.value or "").strip())
                set_setting(conn, "gov_portal_url", (g_tf.value or "").strip())
                set_setting(conn, "gov_whatsapp_number", (w_tf.value or "").strip())
                set_setting(conn, "ocr_api_key", (a_tf.value or "").strip())
                if (tot_tf.value or "").strip().isdigit() and (perm_tf.value or "").strip().isdigit():
                    rebuild_rooms(conn, int(tot_tf.value), int(perm_tf.value))
                if (e1.value or "").strip(): conn.execute("UPDATE employees SET name=? WHERE id=1", (e1.value.strip(),))
                if (p1.value or "").strip(): conn.execute("UPDATE employees SET pin_hash=? WHERE id=1", (hash_pw(p1.value.strip()),))
                if (e2.value or "").strip(): conn.execute("UPDATE employees SET name=? WHERE id=2", (e2.value.strip(),))
                if (p2.value or "").strip(): conn.execute("UPDATE employees SET pin_hash=? WHERE id=2", (hash_pw(p2.value.strip()),))
                conn.commit(); apply_page_props(); notify("تم حفظ الإعدادات وتحديث الغرف"); show_home()
            render_screen([nav_header("الإعدادات", show_home), h_tf, tot_tf, perm_tf, g_tf, w_tf, a_tf, ft.Divider(), e1, p1, e2, p2, ft.ElevatedButton("حفظ", on_click=save_set, width=400)])

          def export_csv():
            try:
                out_path = os.path.join(get_storage_dir(), f"hotel_logs_{date.today().isoformat()}.csv")
                logs = conn.execute("SELECT * FROM gov_logs").fetchall()
                with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f)
                    w.writerow(["ID", "الغرفة", "الاسم", "الرقم القومي", "الميلاد", "النوع", "المحافظة", "العنوان", "المهنة", "الديانة", "الهاتف", "الدخول", "الموظف", "الحالة", "التاريخ"])
                    w.writerows(logs)
                notify(f"تم التصدير: {out_path}")
            except Exception as ex:
                notify(f"خطأ: {ex}")

        if check_activation(conn):
            show_login()
        else:
            show_activation()
    except Exception:
        page.clean()
        page.add(ft.Text("App Error: " + traceback.format_exc(), color="red", selectable=True))
        page.update()

ft.app(target=main)
