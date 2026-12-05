import sys, types, os, traceback, csv, shutil, urllib.parse
from datetime import datetime, date, timedelta

if "certifi" not in sys.modules:
    _c = types.ModuleType("certifi")
    _c.where = lambda: ""
    sys.modules["certifi"] = _c

import flet as ft
from db import (
    init_db, load_info, get_setting, set_setting, hash_pw,
    get_storage_dir, get_device_code, check_activation, rebuild_rooms, get_logo_path
)
from db import (
    init_db, load_info, get_setting, set_setting, hash_pw,
    get_storage_dir, get_device_code, check_activation, rebuild_rooms, get_logo_path, get_demo_remaining
)

from ui_rooms import open_room_screen
from tools import generate_shift_pdf, build_whatsapp_url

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
            page.padding = 0
            page.bgcolor = p.get("bg")
            base_dir = os.path.dirname(os.path.abspath(__file__))
            bg_path = os.path.join(base_dir, "assets", "bg.jpg")
            
            content_col = ft.Container(
                padding=14,
                expand=True,
                content=ft.Column(controls, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
            )
            
            if os.path.exists(bg_path):
                page.add(
                    ft.Stack([
                        ft.Image(src=bg_path, fit=ft.ImageFit.COVER, opacity=0.18, expand=True),
                        content_col
                    ], expand=True)
                )
            else:
                page.add(content_col)
            page.update()


        def nav_header(title, back_fn):
            p = palette()
            return ft.Row([
                ft.IconButton(icon=ft.icons.ARROW_BACK, icon_color=p.get("text"), on_click=lambda e: back_fn()),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=p.get("text"), expand=True)
            ])

        def logo_widget(size=72):
            p = palette()
            lp = get_logo_path(conn)
            if lp and os.path.exists(lp):
                return ft.Image(src=lp, width=size, height=size, fit=ft.ImageFit.CONTAIN, border_radius=12)
            return ft.Icon(ft.icons.APARTMENT, size=size, color=p.get("accent"))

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
                ft.Container(height=25),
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
            emp_dd = ft.Dropdown(
                label="اختر الموظف",
                value=str(first_emp[0]),
                options=[ft.dropdown.Option(str(e[0]), e[1]) for e in emps],
                on_change=lambda e: sel.update({"data": next(x for x in emps if str(x[0]) == e.control.value)})
            )

            def do_login(e):
                if hash_pw((pin_tf.value or "").strip()) == sel.get("data")[2]:
                    state.update({"active_emp": sel.get("data")[1]})
                    show_home()
                else:
                    notify("الرقم السري غير صحيح!")

            render_screen([
                ft.Container(height=25),
                ft.Row([logo_widget(80)], alignment=ft.MainAxisAlignment.CENTER),
                ft.Text(get_setting(conn, "hotel_name", info.get("hotel_name", "إدارة الفندق")), size=24, weight=ft.FontWeight.BOLD, color=p.get("text"), text_align=ft.TextAlign.CENTER),
                ft.Container(padding=16, bgcolor=p.get("card"), border_radius=12, border=ft.border.all(1, p.get("border")),
                    content=ft.Column([emp_dd, pin_tf, ft.ElevatedButton("دخول", icon=ft.icons.LOGIN, on_click=do_login, width=300, height=45)], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
            ])

        def show_home():
            p = palette()
            rows = conn.execute("SELECT room_no, room_type, status, guest_name, room_label, floor_name, rate, paid FROM rooms ORDER BY room_no").fetchall()
            filtered = [r for r in rows if state.get("filter") == "all" or r[2] == state.get("filter")]
            grid = ft.GridView(runs_count=3, max_extent=135, child_aspect_ratio=0.95, spacing=8, run_spacing=8)

            for r_no, r_type, st, g_name, r_lbl, r_flr, r_rate, r_paid in filtered:
                rem = max(0.0, float(r_rate or 0) - float(r_paid or 0)) if st == "occupied" else 0.0
                bg_c = "#D97706" if st == "cleaning" else (("#2563EB" if r_type == "permanent" else "#DC2626") if st == "occupied" else "#16A34A")
                lbl = "تنظيف" if st == "cleaning" else (("دائم" if r_type == "permanent" else "مشغولة") if st == "occupied" else "شاغرة")
                unit_title = (r_lbl or "").strip() or f"غرفة {r_no}"
                floor_sub = (r_flr or "").strip()
                rem_badge = f"متبقي {int(rem)}" if rem > 0 else (g_name or "-")[:12]

                grid.controls.append(ft.Container(
                    bgcolor=bg_c, border_radius=10, padding=7,
                    border=ft.border.all(2, "#FACC15") if rem > 0 else None,
                    on_click=lambda e, num=r_no: open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, num),
                    content=ft.Column([
                        ft.Text(unit_title[:13], size=14, weight=ft.FontWeight.BOLD, color="#FFFFFF", max_lines=1),
                        ft.Text(floor_sub[:14] if floor_sub else lbl, size=10, color="#F8FAFC", max_lines=1),
                        ft.Text(rem_badge, size=11, weight=ft.FontWeight.BOLD if rem > 0 else ft.FontWeight.NORMAL, color="#FEF08A" if rem > 0 else "#E2E8F0", max_lines=1)
                    ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)
                ))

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
                ft.Row([
                    logo_widget(34),
                    ft.Text(f"مرحباً، {state.get('active_emp')}", size=16, weight=ft.FontWeight.BOLD, color=p.get("text"), expand=True),
                    ft.IconButton(ft.icons.BRIGHTNESS_6, icon_color=p.get("accent"), on_click=toggle_theme),
                    ft.IconButton(ft.icons.LOGOUT, icon_color="#EF4444", on_click=lambda e: show_login())
                ]),
                ft.Row([
                    ft.ElevatedButton("الكاشير والملاحظات", icon=ft.icons.POINT_OF_SALE, on_click=lambda e: show_cashier(), expand=True),
                    ft.ElevatedButton("السجل الحكومي", icon=ft.icons.ASSIGNMENT_IND, on_click=lambda e: show_gov_logs(), expand=True)
                ], spacing=8),
                ft.Row([
                    ft.ElevatedButton("الإعدادات", icon=ft.icons.SETTINGS, on_click=lambda e: show_settings(), expand=True),
                    ft.ElevatedButton("تصدير CSV", icon=ft.icons.DOWNLOAD, on_click=lambda e: export_csv(0), expand=True)
                ], spacing=8),
                ft.Row([
                    ft.TextButton("الكل", on_click=lambda e: set_f("all")),
                    ft.TextButton("شاغرة", on_click=lambda e: set_f("vacant")),
                    ft.TextButton("مشغولة", on_click=lambda e: set_f("occupied")),
                    ft.TextButton("تنظيف", on_click=lambda e: set_f("cleaning"))
                ], alignment=ft.MainAxisAlignment.SPACE_AROUND),
                grid
            ])

        def show_cashier():
            p = palette()
            last_ho = conn.execute("SELECT created_at FROM handovers ORDER BY id DESC LIMIT 1").fetchone()
            since = last_ho[0] if last_ho else "2000-01-01 00:00"
            inc = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at > ?", (since,)).fetchone()[0]
            exp = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at > ?", (since,)).fetchone()[0]
            net = inc - exp

            occ_rows = conn.execute("SELECT room_no, room_label, floor_name, guest_name, rate, paid FROM rooms WHERE status='occupied'").fetchall()
            unpaid_list = []
            for r_no, r_lbl, r_flr, g_name, r_rate, r_paid in occ_rows:
                rem = max(0.0, float(r_rate or 0) - float(r_paid or 0))
                if rem > 0:
                    lbl = f"{(r_lbl or f'غرفة {r_no}')} ({r_flr or ''})".strip()
                    unpaid_list.append((lbl, g_name or "نزيل", rem))

            exp_amt = ft.TextField(label="قيمة المصروف", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
            exp_note = ft.TextField(label="بيان المصروف", expand=True)

            note_room_tf = ft.TextField(label="الغرفة/الدور (اختياري)", expand=True)
            note_body_tf = ft.TextField(label="ملاحظة صيانة أو تنبيه (مثلاً: الدور الأول يحتاج إنارة)", expand=True)

            def add_exp(e):
                try:
                    val = float(exp_amt.value or 0)
                except ValueError:
                    return notify("أدخل مبلغاً صحيحاً")
                if val <= 0:
                    return
                conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                    (state.get("active_emp"), "expense", val, 0, (exp_note.value or "").strip() or "مصروف عام", datetime.now().strftime("%Y-%m-%d %H:%M")))
                conn.commit()
                notify("تم تسجيل المصروف")
                show_cashier()

            def add_shift_note(e):
                txt = (note_body_tf.value or "").strip()
                if not txt:
                    return notify("اكتب نص الملاحظة أولاً")
                conn.execute("INSERT INTO shift_notes (emp_name, room_label, note_text, created_at) VALUES (?,?,?,?)",
                    (state.get("active_emp") or "", (note_room_tf.value or "").strip(), txt, datetime.now().strftime("%Y-%m-%d %H:%M")))
                conn.commit()
                notify("تمت إضافة الملاحظة لسجل الكاشير والمدير")
                show_cashier()

            def resolve_note(nid):
                conn.execute("UPDATE shift_notes SET is_resolved=1 WHERE id=?", (nid,))
                conn.commit()
                show_cashier()
            
            def build_pdf_and_send(is_handover=False):
                hotel_name = get_setting(conn, "hotel_name", info.get("hotel_name", "الفندق"))
                mgr_wa = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
                txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 20").fetchall()
                active_notes = conn.execute("SELECT room_label, note_text, emp_name FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
                recent_logs = conn.execute("SELECT room_no, guest_name, national_id, check_in_date FROM gov_logs ORDER BY id DESC LIMIT 15").fetchall()

                # جلب تفاصيل مصاريف الوردية الحالية
                shift_exps = conn.execute("SELECT note, amount FROM transactions WHERE kind='expense' AND created_at > ?", (since,)).fetchall()
                exp_details = "\n".join([f"• {e[0]}: {e[1]:,.0f} ج.م" for e in shift_exps]) if shift_exps else "• لا توجد مصروفات"

                # جلب تفاصيل المتبقي على النزلاء
                total_unpaid = sum(u[2] for u in unpaid_list)
                unpaid_details = "\n".join([f"• {u[0]} ({u[1]}): متبقي *{u[2]:,.0f} ج.م*" for u in unpaid_list]) if unpaid_list else "• لا توجد مبالغ متبقية"

                # جلب ملاحظات الصيانة والإدارة النشطة
                notes_details = "\n".join([f"• {n[0] + ': ' if n[0] else ''}{n[1]}" for n in active_notes]) if active_notes else "• لا توجد ملاحظات"

                # حساب إحصائيات الغرف الحالية
                all_rooms = conn.execute("SELECT status, room_type FROM rooms").fetchall()
                occ_perm = sum(1 for r in all_rooms if r[0] == "occupied" and r[1] == "permanent")
                occ_daily = sum(1 for r in all_rooms if r[0] == "occupied" and r[1] != "permanent")
                vac_cnt = sum(1 for r in all_rooms if r[0] == "vacant")
                cln_cnt = sum(1 for r in all_rooms if r[0] == "cleaning")

                pdf_name = f"shift_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
                pdf_path = os.path.join(get_storage_dir(), pdf_name)
                try:
                    generate_shift_pdf(pdf_path, hotel_name, get_logo_path(conn), state.get("active_emp") or "", inc, exp, net, txs, unpaid_list, active_notes, recent_logs)
                except Exception as ex:
                    notify(f"خطأ في إنشاء PDF: {ex}")
                    return

                if is_handover:
                    conn.execute("INSERT INTO handovers (from_emp, cash_amount, note, created_at) VALUES (?,?,?,?)",
                        (state.get("active_emp"), net, f"تسليم وردية {net}", datetime.now().strftime("%Y-%m-%d %H:%M")))
                    conn.commit()

                now_str = datetime.now().strftime("%Y-%m-%d | %I:%M %p")
                title_lbl = "تقرير تسليم الوردية الشامل" if is_handover else "تقرير متابعة الوردية الشامل"

                summary_msg = (
                    f"📊 *{title_lbl}*\n"
                    f"🏨 *المنشأة:* {hotel_name}\n"
                    f"👤 *الموظف:* {state.get('active_emp')}\n"
                    f"📅 *التوقيت:* {now_str}\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"💰 *الملخص المالي (الكاشير):*\n"
                    f"• إجمالي التحصيل: *{inc:,.0f} ج.م*\n"
                    f"• إجمالي المصروفات: *{exp:,.0f} ج.م*\n"
                    f"✅ *صافي الصندوق:* *{net:,.0f} ج.م*\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"🧾 *تفاصيل مصاريف الوردية:*\n"
                    f"{exp_details}\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"⚠️ *المبالغ المتبقية على النزلاء:*\n"
                    f"{unpaid_details}\n"
                    f"📌 *إجمالي المتبقي:* *{total_unpaid:,.0f} ج.م*\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"📝 *ملاحظات الصيانة والإدارة:*\n"
                    f"{notes_details}\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"🛏️ *حالة الغرف الآن:*\n"
                    f"• مشغولة: *{occ_perm + occ_daily}* ({occ_perm} دائم + {occ_daily} يومي)\n"
                    f"• شاغرة: *{vac_cnt}* | تنظيف: *{cln_cnt}*\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"📄 *تم حفظ نسخة PDF على الهاتف:*\n{pdf_name}"
                )
                page.set_clipboard(summary_msg)
                page.launch_url(build_whatsapp_url(mgr_wa, summary_msg))
                notify("تم حفظ تقرير PDF ونسخ التقرير الشامل وفتح واتساب المدير!")
                if is_handover:
                    show_home()


            unpaid_widgets = [
                ft.Container(padding=8, bgcolor="#451A03", border_radius=8, border=ft.border.all(1, "#F59E0B"),
                    content=ft.Text(f"⚠️ {u[0]} ({u[1]}): متبقي {u[2]} ج.م", color="#FDE68A", size=12, weight=ft.FontWeight.BOLD))
                for u in unpaid_list
            ]

            notes_rows = conn.execute("SELECT id, room_label, note_text, emp_name, created_at FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
            notes_widgets = [
                ft.Container(padding=8, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, p.get("border")),
                    content=ft.Row([
                        ft.Column([
                            ft.Text(f"📌 {n[1] + ': ' if n[1] else ''}{n[2]}", color=p.get("text"), size=12, weight=ft.FontWeight.BOLD),
                            ft.Text(f"بواسطة: {n[3]} | {n[4]}", color=p.get("sub"), size=10)
                        ], expand=True),
                        ft.IconButton(ft.icons.CHECK_CIRCLE_OUTLINE, icon_color="#22C55E", tooltip="تم الحل", on_click=lambda e, nid=n[0]: resolve_note(nid))
                    ]))
                for n in notes_rows
            ]

            txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 15").fetchall()
            tx_list = [
                ft.Container(padding=8, bgcolor=p.get("card"), border_radius=8,
                    content=ft.Text(f"{'➕' if t[1]=='income' else '➖'} {t[2]} ج.م | {t[3]} ({t[0]})", color="#22C55E" if t[1]=="income" else "#F87171", size=12))
                for t in txs
            ]

            render_screen([
                nav_header("الكاشير والملاحظات", show_home),
                ft.Container(padding=14, bgcolor=p.get("card"), border_radius=10, content=ft.Column([
                    ft.Text(f"التحصيل: {inc} ج.م", color="#22C55E", size=16, weight=ft.FontWeight.BOLD),
                    ft.Text(f"المصروفات: {exp} ج.م", color="#F87171", size=16, weight=ft.FontWeight.BOLD),
                    ft.Divider(),
                    ft.Text(f"الصافي بالصندوق: {net} ج.م", color=p.get("accent"), size=18, weight=ft.FontWeight.BOLD)
                ])),
                ft.Row([
                    ft.ElevatedButton("تقرير PDF للمدير", icon=ft.icons.PICTURE_AS_PDF, bgcolor="#0284C7", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(False), expand=True),
                    ft.ElevatedButton("تسليم الوردية + PDF", icon=ft.icons.SEND, bgcolor="#2563EB", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(True), expand=True),
                ], spacing=8),
                *( [ft.Text("مستحقات متبقية على الغرف:", weight=ft.FontWeight.BOLD, color="#F59E0B")] + unpaid_widgets if unpaid_widgets else [] ),
                ft.Divider(),
                ft.Text("إضافة مصروف:", weight=ft.FontWeight.BOLD, color=p.get("text")),
                ft.Row([exp_amt, exp_note], spacing=8),
                ft.ElevatedButton("تسجيل مصروف", on_click=add_exp, width=400),
                ft.Divider(),
                ft.Text("سجل ملاحظات الصيانة والإدارة:", weight=ft.FontWeight.BOLD, color=p.get("text")),
                ft.Row([note_room_tf, note_body_tf], spacing=8),
                ft.ElevatedButton("إضافة ملاحظة", icon=ft.icons.NOTE_ADD, on_click=add_shift_note, width=400),
                *notes_widgets,
                ft.Divider(),
                ft.Text("آخر حركات الكاشير:", weight=ft.FontWeight.BOLD, color=p.get("text")),
                *tx_list
            ])

        def show_gov_logs():
            p = palette()
            logs = conn.execute("SELECT room_no, guest_name, national_id, governorate, check_in_date FROM gov_logs ORDER BY id DESC LIMIT 30").fetchall()
            items = [ft.Container(padding=10, bgcolor=p.get("card"), border_radius=8, content=ft.Row([
                ft.Column([
                    ft.Text(f"وحدة {l[0]} - {l[1]}", weight=ft.FontWeight.BOLD, color=p.get("text")),
                    ft.Text(f"هوية: {l[2]} | {l[3]} | {l[4]}", size=12, color=p.get("sub"))
                ], expand=True),
                ft.IconButton(ft.icons.COPY, icon_color=p.get("accent"), on_click=lambda e, nid=l[2]: copy_text("رقم الهوية", nid))
            ])) for l in logs]
            render_screen([
                nav_header("السجل الحكومي", show_home),
                ft.Row([
                    ft.ElevatedButton("تقرير اليوم", on_click=lambda e: export_csv(1), expand=True),
                    ft.ElevatedButton("أسبوعي", on_click=lambda e: export_csv(7), expand=True),
                    ft.ElevatedButton("شهري", on_click=lambda e: export_csv(30), expand=True)
                ], spacing=6),
                *(items if items else [ft.Text("لا توجد سجلات", color=p.get("sub"))])
            ])

        def show_settings():
            h_tf = ft.TextField(label="اسم الفندق", value=get_setting(conn, "hotel_name", info.get("hotel_name", "")))
            tot_tf = ft.TextField(label="إجمالي عدد الغرف", value=str(get_setting(conn, "total_rooms", info.get("total_rooms", 38))), keyboard_type=ft.KeyboardType.NUMBER)
            perm_tf = ft.TextField(label="عدد الغرف الدائمة", value=str(get_setting(conn, "permanent_rooms", info.get("permanent_rooms", 20))), keyboard_type=ft.KeyboardType.NUMBER)
            mgr_tf = ft.TextField(label="رقم واتساب المدير (لاستلام تقارير PDF)", value=get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", "")), keyboard_type=ft.KeyboardType.PHONE)
            g_tf = ft.TextField(label="رابط البوابة الحكومية", value=get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "")))
            w_tf = ft.TextField(label="رقم واتساب التسجيل", value=get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", "")))
            a_tf = ft.TextField(label="مفتاح OCR API", value=get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))

            emps = conn.execute("SELECT id, name FROM employees ORDER BY id").fetchall()
            it_e = iter(emps)
            emp1 = next(it_e, (1, ""))
            emp2 = next(it_e, (2, ""))
            e1 = ft.TextField(label="الموظف الأول", value=emp1[1])
            p1 = ft.TextField(label="رقم سري جديد 1", password=True)
            e2 = ft.TextField(label="الموظف الثاني", value=emp2[1])
            p2 = ft.TextField(label="رقم سري جديد 2", password=True)

            def on_pick_logo(e: ft.FilePickerResultEvent):
                if not e.files: return
                src = next(iter(e.files)).path
                dst = os.path.join(get_storage_dir(), "custom_logo.png")
                shutil.copyfile(src, dst)
                set_setting(conn, "custom_logo_path", dst)
                notify("تم تحديث شعار الفندق بنجاح!")
                show_settings()

            fp_logo = ft.FilePicker(on_result=on_pick_logo)
            page.overlay.append(fp_logo)

            def save_set(e):
                set_setting(conn, "hotel_name", (h_tf.value or "").strip())
                set_setting(conn, "manager_whatsapp", (mgr_tf.value or "").strip())
                set_setting(conn, "gov_portal_url", (g_tf.value or "").strip())
                set_setting(conn, "gov_whatsapp_number", (w_tf.value or "").strip())
                set_setting(conn, "ocr_api_key", (a_tf.value or "").strip())
                if (tot_tf.value or "").strip().isdigit() and (perm_tf.value or "").strip().isdigit():
                    rebuild_rooms(conn, int(tot_tf.value), int(perm_tf.value))
                if (e1.value or "").strip():
                    conn.execute("UPDATE employees SET name=? WHERE id=1", (e1.value.strip(),))
                if (p1.value or "").strip():
                    conn.execute("UPDATE employees SET pin_hash=? WHERE id=1", (hash_pw(p1.value.strip()),))
                if (e2.value or "").strip():
                    conn.execute("UPDATE employees SET name=? WHERE id=2", (e2.value.strip(),))
                if (p2.value or "").strip():
                    conn.execute("UPDATE employees SET pin_hash=? WHERE id=2", (hash_pw(p2.value.strip()),))
                conn.commit()
                apply_page_props()
                notify("تم حفظ الإعدادات وتحديث الغرف")
                show_home()

            render_screen([
                nav_header("الإعدادات", show_home),
                ft.Row([logo_widget(60), ft.ElevatedButton("تغيير شعار الفندق", icon=ft.icons.IMAGE, on_click=lambda e: fp_logo.pick_files(allow_multiple=False), expand=True)], spacing=10),
                h_tf, mgr_tf, tot_tf, perm_tf, g_tf, w_tf, a_tf,
                ft.Divider(),
                e1, p1, e2, p2,
                ft.ElevatedButton("حفظ", on_click=save_set, width=400)
            ])

        def export_csv(days=0):
            try:
                tag = f"last_{days}d" if days > 0 else "all"
                out_path = os.path.join(get_storage_dir(), f"hotel_{tag}_{date.today().isoformat()}.csv")
                q = "SELECT * FROM gov_logs" if days == 0 else f"SELECT * FROM gov_logs WHERE created_at >= '{(datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')}'"
                logs = conn.execute(q).fetchall()
                with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f)
                    w.writerow(["ID", "الوحدة", "الاسم", "الهوية", "الميلاد", "النوع", "المحافظة", "العنوان", "المهنة", "الديانة/الجنسية", "الهاتف", "الدخول", "الموظف", "الحالة", "التاريخ"])
                    w.writerows(logs)
                txt = "\n".join([f"وحدة {r[1]} | {r[2]} | {r[3]} | {r[11]}" for r in logs[:30]])
                if txt:
                    page.set_clipboard(txt)
                    page.launch_url(f"whatsapp://send?text={urllib.parse.quote(txt)}")
                notify("تم تجهيز التقرير ونسخه وفتح واتساب!")
            except Exception as ex:
                notify(f"خطأ: {ex}")
        show_login()
    except Exception:
        page.clean()
        page.add(ft.Text("App Error: " + traceback.format_exc(), color="red", selectable=True))
        page.update()

ft.app(target=main)

