import sys, types, os, traceback, csv, shutil, urllib.parse
from datetime import datetime, date, timedelta

if "certifi" not in sys.modules:
    _c = types.ModuleType("certifi")
    _c.where = lambda: ""
    sys.modules["certifi"] = _c

import flet as ft
from db import (
    init_db, load_info, get_setting, set_setting, hash_pw,
    get_storage_dir, get_device_code, check_activation, rebuild_rooms,
    get_logo_path, get_room_charges_total, get_db_path
)
from ui_rooms import open_room_screen
from tools import generate_shift_pdf, build_whatsapp_url
from lang import tr
from reports import build_period_card
 
CURRENCIES = {
    "EGP": ("ج.م", "EGP"),
    "SAR": ("ر.س", "SAR"),
    "AED": ("د.إ", "AED"),
    "USD": ("$", "USD"),
    "EUR": ("€", "EUR"),
    "KWD": ("د.ك", "KWD"),
}

def main(page: ft.Page):
    try:
        conn = init_db()
        info = load_info()
        state = {
            "theme": get_setting(conn, "theme", "navy"),
            "lang": get_setting(conn, "lang", "ar"),
            "active_emp": None,
            "filter": "all"
        }

        def get_curr():
            lang = state.get("lang", "ar")
            return get_setting(conn, "currency_en" if lang == "en" else "currency_ar", "EGP" if lang == "en" else "ج.م")

        def apply_page_props():
            lang = state.get("lang", "ar")
            page.title = str(get_setting(conn, "hotel_name", info.get("hotel_name", tr(lang, "app_title"))))
            page.rtl = (lang == "ar")
            page.theme_mode = ft.ThemeMode.LIGHT if state.get("theme") == "light" else ft.ThemeMode.DARK
            page.theme = ft.Theme(color_scheme_seed="#0EA5E9", use_material3=True)
            page.dark_theme = ft.Theme(color_scheme_seed="#38BDF8", use_material3=True)
        apply_page_props()


        def toggle_lang(refresh_fn):
            new_l = "en" if state.get("lang", "ar") == "ar" else "ar"
            state.update({"lang": new_l})
            set_setting(conn, "lang", new_l)
            apply_page_props()
            refresh_fn()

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
                notify(f"Copied: {label}")
            else:
                notify(f"Empty: {label}")

        def palette():
            if state.get("theme") == "light":
                return {
                    "bg": "#F8FAFC",
                    "card": "#FFFFFF",
                    "border": "#E2E8F0",
                    "text": "#0F172A",
                    "sub": "#64748B",
                    "accent": "#0284C7"
                }
            return {
                "bg": "#090D16",
                "card": "#111827",
                "border": "#1F2937",
                "text": "#F9FAFB",
                "sub": "#9CA3AF",
                "accent": "#38BDF8"
            }

        def render_screen(controls):
            p = palette()
            page.clean()
            page.padding = 0
            page.bgcolor = p.get("bg")
            base_dir = os.path.dirname(os.path.abspath(__file__))
            bg_path = os.path.join(base_dir, "assets", "bg.jpg")
            content_col = ft.Container(
                padding=14, expand=True,
                content=ft.Column(controls, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
            )
            if os.path.exists(bg_path):
                page.add(ft.Stack([ft.Image(src=bg_path, fit=ft.ImageFit.COVER, opacity=0.18, expand=True), content_col], expand=True))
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
            lang = state.get("lang", "ar")
            dev_code = get_device_code(conn)
            key_tf = ft.TextField(label=tr(lang, "enter_key"), text_align=ft.TextAlign.CENTER)

            def do_activate(e):
                if check_activation(conn, key_tf.value):
                    notify(tr(lang, "act_success"))
                    show_login()
                else:
                    notify(tr(lang, "act_fail"))

            render_screen([
                ft.Row([ft.TextButton(tr(lang, "lang_btn"), on_click=lambda e: toggle_lang(show_activation))], alignment=ft.MainAxisAlignment.END),
                ft.Icon(ft.icons.LOCK_OUTLINE, size=60, color=p.get("accent")),
                ft.Text(tr(lang, "activate_title"), size=22, weight=ft.FontWeight.BOLD, color=p.get("text"), text_align=ft.TextAlign.CENTER),
                ft.Container(padding=16, bgcolor=p.get("card"), border_radius=12, border=ft.border.all(1, p.get("border")),
                    content=ft.Column([
                        ft.Text(tr(lang, "device_code"), color=p.get("sub")),
                        ft.Row([
                            ft.Text(dev_code, size=24, weight=ft.FontWeight.BOLD, color=p.get("accent")),
                            ft.IconButton(ft.icons.COPY, icon_color=p.get("accent"), on_click=lambda e: copy_text("Device Code", dev_code))
                        ], alignment=ft.MainAxisAlignment.CENTER),
                        key_tf,
                        ft.ElevatedButton(tr(lang, "activate_now"), icon=ft.icons.VERIFIED, on_click=do_activate, width=300, height=45),
                        ft.OutlinedButton(tr(lang, "continue_demo"), icon=ft.icons.PLAY_ARROW, on_click=lambda e: show_login(), width=300, height=42)
                    ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
            ])

        def show_login():
            p = palette()
            lang = state.get("lang", "ar")
            emps = conn.execute("SELECT id, name, pin_hash FROM employees").fetchall()
            first_emp = next(iter(emps), (1, "Staff", hash_pw("1111")))
            sel = {"data": first_emp}
            pin_tf = ft.TextField(label=tr(lang, "pin_label"), password=True, can_reveal_password=True, keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER)
            emp_dd = ft.Dropdown(
                label=tr(lang, "select_emp"),
                value=str(first_emp[0]),
                options=[ft.dropdown.Option(str(e[0]), e[1]) for e in emps],
                on_change=lambda e: sel.update({"data": next(x for x in emps if str(x[0]) == e.control.value)})
            )

            def do_login(e):
                if hash_pw((pin_tf.value or "").strip()) == sel.get("data")[2]:
                    state.update({"active_emp": sel.get("data")[1]})
                    show_home()
                else:
                    notify(tr(lang, "wrong_pin"))

            render_screen([
                ft.Row([ft.TextButton(tr(lang, "lang_btn"), on_click=lambda e: toggle_lang(show_login))], alignment=ft.MainAxisAlignment.END),
                ft.Row([logo_widget(80)], alignment=ft.MainAxisAlignment.CENTER),
                ft.Text(get_setting(conn, "hotel_name", info.get("hotel_name", tr(lang, "app_title"))), size=24, weight=ft.FontWeight.BOLD, color=p.get("text"), text_align=ft.TextAlign.CENTER),
                ft.Container(padding=16, bgcolor=p.get("card"), border_radius=12, border=ft.border.all(1, p.get("border")),
                    content=ft.Column([emp_dd, pin_tf, ft.ElevatedButton(tr(lang, "login_btn"), icon=ft.icons.LOGIN, on_click=do_login, width=300, height=45)], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
            ])
        def show_home():
            p = palette()
            lang = state.get("lang", "ar")
            is_act = check_activation(conn)
            rows = conn.execute("SELECT room_no, room_type, status, guest_name, room_label, floor_name, rate, paid FROM rooms ORDER BY room_no").fetchall()
            filtered = [r for r in rows if state.get("filter") == "all" or r[2] == state.get("filter")]
            grid = ft.GridView(runs_count=3, max_extent=135, child_aspect_ratio=0.95, spacing=8, run_spacing=8)

            def handle_room_click(num):
                if not is_act and num > 3:
                    notify(tr(lang, "demo_limit"))
                    show_activation()
                    return
                open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, num)

            for r_no, r_type, st, g_name, r_lbl, r_flr, r_rate, r_paid in filtered:
                locked = (not is_act and r_no > 3)
                extra_c = get_room_charges_total(conn, r_no) if st == "occupied" else 0.0
                rem = max(0.0, (float(r_rate or 0) + extra_c) - float(r_paid or 0)) if st == "occupied" else 0.0
                bg_c = "#475569" if locked else ("#D97706" if st == "cleaning" else (("#2563EB" if r_type == "permanent" else "#DC2626") if st == "occupied" else "#16A34A"))
                lbl = "DEMO" if locked else (tr(lang, "st_cleaning") if st == "cleaning" else ((tr(lang, "st_perm") if r_type == "permanent" else tr(lang, "st_occ")) if st == "occupied" else tr(lang, "st_vac")))
                unit_title = (r_lbl or "").strip() or f"{tr(lang, 'room_prefix')} {r_no}"
                floor_sub = (r_flr or "").strip()
                rem_badge = "LOCK" if locked else (f"{tr(lang, 'rem_badge')} {int(rem)}" if rem > 0 else (g_name or "-")[:12])

                card = ft.Container(
                    bgcolor=bg_c, border_radius=10, padding=7,
                    border=ft.border.all(2, "#FACC15") if (rem > 0 and not locked) else None,
                    on_click=lambda e, num=r_no: handle_room_click(num),
                    content=ft.Column([
                        ft.Text(unit_title[:13], size=14, weight=ft.FontWeight.BOLD, color="#FFFFFF", max_lines=1),
                        ft.Text(floor_sub[:14] if floor_sub else lbl, size=10, color="#F8FAFC", max_lines=1),
                        ft.Text(rem_badge, size=11, weight=ft.FontWeight.BOLD if rem > 0 else ft.FontWeight.NORMAL, color="#FEF08A" if rem > 0 else "#E2E8F0", max_lines=1)
                    ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)
                )
                grid.controls.append(card)

            def set_f(f):
                state.update({"filter": f})
                show_home()

            def toggle_theme(e):
                new_t = "light" if state.get("theme") == "navy" else "navy"
                state.update({"theme": new_t})
                set_setting(conn, "theme", new_t)
                apply_page_props()
                show_home()

            demo_banner = []
            if not is_act:
                demo_banner = [ft.Container(
                    padding=8, bgcolor="#78350F", border_radius=8,
                    on_click=lambda e: show_activation(),
                    content=ft.Row([
                        ft.Icon(ft.icons.LOCK_OPEN, color="#FDE68A", size=18),
                        ft.Text(tr(lang, "demo_limit"), color="#FDE68A", size=11, expand=True)
                    ])
                )]

            render_screen([
                ft.Row([
                    logo_widget(34),
                    ft.Text(f"{tr(lang, 'welcome')} {state.get('active_emp')}", size=15, weight=ft.FontWeight.BOLD, color=p.get("text"), expand=True),
                    ft.TextButton(tr(lang, "lang_btn"), on_click=lambda e: toggle_lang(show_home)),
                    ft.IconButton(ft.icons.BRIGHTNESS_6, icon_color=p.get("accent"), on_click=toggle_theme),
                    ft.IconButton(ft.icons.LOGOUT, icon_color="#EF4444", on_click=lambda e: show_login())
                ]),
                *demo_banner,
                ft.Row([
                    ft.ElevatedButton(tr(lang, "cashier_btn"), icon=ft.icons.POINT_OF_SALE, on_click=lambda e: show_cashier(), expand=True),
                    ft.ElevatedButton(tr(lang, "gov_btn"), icon=ft.icons.ASSIGNMENT_IND, on_click=lambda e: show_gov_logs(), expand=True)
                ], spacing=8),
                ft.Row([
                    ft.ElevatedButton(tr(lang, "settings_btn"), icon=ft.icons.SETTINGS, on_click=lambda e: show_settings(), expand=True),
                    ft.ElevatedButton(tr(lang, "export_btn"), icon=ft.icons.DOWNLOAD, on_click=lambda e: export_csv(0), expand=True)
                ], spacing=8),
                ft.Row([
                    ft.TextButton(tr(lang, "f_all"), on_click=lambda e: set_f("all")),
                    ft.TextButton(tr(lang, "f_vacant"), on_click=lambda e: set_f("vacant")),
                    ft.TextButton(tr(lang, "f_occupied"), on_click=lambda e: set_f("occupied")),
                    ft.TextButton(tr(lang, "f_cleaning"), on_click=lambda e: set_f("cleaning"))
                ], alignment=ft.MainAxisAlignment.SPACE_AROUND),
                grid
            ])
        def show_cashier():
            p = palette()
            lang = state.get("lang", "ar")
            curr = get_curr()
            last_ho = conn.execute("SELECT created_at FROM handovers ORDER BY id DESC LIMIT 1").fetchone()
            since = last_ho[0] if last_ho else "2000-01-01 00:00"
            inc = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at > ?", (since,)).fetchone()[0]
            exp = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at > ?", (since,)).fetchone()[0]
            net = inc - exp
            d7 = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
            d30 = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
            inc_7d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at >= ?", (d7,)).fetchone()[0]
            exp_7d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at >= ?", (d7,)).fetchone()[0]
            inc_30d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at >= ?", (d30,)).fetchone()[0]
            exp_30d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at >= ?", (d30,)).fetchone()[0]

        def send_period_report(days_lbl, p_inc, p_exp):
                hotel_name = get_setting(conn, "hotel_name", info.get("hotel_name", "Hotel"))
                mgr_wa = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
                msg = (
                    f"📊 *تقرير مالي ({days_lbl}) - {hotel_name}*\n"
                    f"• إجمالي التحصيل: *{p_inc:,.0f} {curr}*\n"
                    f"• إجمالي المصروفات: *{p_exp:,.0f} {curr}*\n"
                    f"✅ *صافي الربح:* *{(p_inc - p_exp):,.0f} {curr}*"
                )
                page.set_clipboard(msg)
                page.launch_url(build_whatsapp_url(mgr_wa, msg))
                notify("تم نسخ التقرير المالي وفتح واتساب!")

            period_card = ft.Container(
                padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("border")),
                content=ft.Column([
                    ft.Text("📅 الملخص المالي (أسبوعي / شهري) | Financial Summary", weight=ft.FontWeight.BOLD, color=p.get("accent"), size=13),
                    ft.Row([
                        ft.Text(f"7 أيام (7d): + {inc_7d:,.0f} | - {exp_7d:,.0f} = {(inc_7d - exp_7d):,.0f} {curr}", size=12, color=p.get("text"), expand=True),
                        ft.IconButton(ft.icons.SEND, icon_color="#22C55E", icon_size=18, on_click=lambda e: send_period_report("آخر 7 أيام / 7d", inc_7d, exp_7d))
                    ]),
                    ft.Row([
                        ft.Text(f"30 يوم (30d): + {inc_30d:,.0f} | - {exp_30d:,.0f} = {(inc_30d - exp_30d):,.0f} {curr}", size=12, color=p.get("text"), expand=True),
                        ft.IconButton(ft.icons.SEND, icon_color="#38BDF8", icon_size=18, on_click=lambda e: send_period_report("آخر 30 يوم / 30d", inc_30d, exp_30d))
                    ])
                ], spacing=4)
            )

            all_r = conn.execute("SELECT room_no, status, rate FROM rooms").fetchall()
            tot_r = max(1, len(all_r))
            occ_r = [r for r in all_r if r[1] == "occupied"]
            occ_cnt = len(occ_r)
            occ_pct = (occ_cnt / tot_r) * 100.0
            occ_rev = sum(float(r[2] or 0) + get_room_charges_total(conn, r[0]) for r in occ_r)
            adr_val = (occ_rev / occ_cnt) if occ_cnt > 0 else 0.0
            revpar_val = occ_rev / tot_r

            occ_rows = conn.execute("SELECT room_no, room_label, floor_name, guest_name, rate, paid FROM rooms WHERE status='occupied'").fetchall()
            unpaid_list = []
            for r_no, r_lbl, r_flr, g_name, r_rate, r_paid in occ_rows:
                ext_c = get_room_charges_total(conn, r_no)
                rem = max(0.0, (float(r_rate or 0) + ext_c) - float(r_paid or 0))
                if rem > 0:
                    lbl = f"{(r_lbl or f'Room {r_no}')} ({r_flr or ''})".strip()
                    unpaid_list.append((lbl, g_name or "Guest", rem))

            exp_amt = ft.TextField(label="Expense", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
            exp_note = ft.TextField(label="Note", expand=True)
            note_room_tf = ft.TextField(label="Room", expand=True)
            note_body_tf = ft.TextField(label="Maintenance Note", expand=True)

            def add_exp(e):
                try:
                    val = float(exp_amt.value or 0)
                except ValueError:
                    return notify("Invalid amount")
                if val <= 0:
                    return
                conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                    (state.get("active_emp"), "expense", val, 0, (exp_note.value or "").strip() or "Expense", datetime.now().strftime("%Y-%m-%d %H:%M")))
                conn.commit()
                notify("Saved")
                show_cashier()

            def add_shift_note(e):
                txt = (note_body_tf.value or "").strip()
                if not txt:
                    return notify("Write note first")
                conn.execute("INSERT INTO shift_notes (emp_name, room_label, note_text, created_at) VALUES (?,?,?,?)",
                    (state.get("active_emp") or "", (note_room_tf.value or "").strip(), txt, datetime.now().strftime("%Y-%m-%d %H:%M")))
                conn.commit()
                notify("Note Added")
                show_cashier()

            def resolve_note(nid):
                conn.execute("UPDATE shift_notes SET is_resolved=1 WHERE id=?", (nid,))
                conn.commit()
                show_cashier()

            def build_pdf_and_send(is_handover=False):
                hotel_name = get_setting(conn, "hotel_name", info.get("hotel_name", "Hotel"))
                mgr_wa = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
                txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 20").fetchall()
                active_notes = conn.execute("SELECT room_label, note_text, emp_name FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
                recent_logs = conn.execute("SELECT room_no, guest_name, national_id, check_in_date FROM gov_logs ORDER BY id DESC LIMIT 15").fetchall()
                pdf_name = f"shift_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
                pdf_path = os.path.join(get_storage_dir(), pdf_name)
                try:
                    generate_shift_pdf(pdf_path, hotel_name, get_logo_path(conn), state.get("active_emp") or "", inc, exp, net, txs, unpaid_list, active_notes, recent_logs)
                except Exception as ex:
                    return notify(f"Error: {ex}")
                if is_handover:
                    conn.execute("INSERT INTO handovers (from_emp, cash_amount, note, created_at) VALUES (?,?,?,?)",
                        (state.get("active_emp"), net, f"Handover {net}", datetime.now().strftime("%Y-%m-%d %H:%M")))
                    conn.commit()
                summary_msg = f"Report - {hotel_name}\nOcc: {occ_pct:.1f}% | ADR: {adr_val:,.0f} | RevPAR: {revpar_val:,.0f}\nIncome: {inc:,.0f} {curr} | Exp: {exp:,.0f} {curr} | Net: {net:,.0f} {curr}"
                page.set_clipboard(summary_msg)
                page.launch_url(build_whatsapp_url(mgr_wa, summary_msg))
                notify("Report Copied & WhatsApp Opened!")
                if is_handover:
                    show_home()

            kpi_card = ft.Container(
                padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("accent")),
                content=ft.Column([
                    ft.Text(tr(lang, "kpi_title"), weight=ft.FontWeight.BOLD, color=p.get("accent"), size=14),
                    ft.Row([
                        ft.Column([ft.Text(tr(lang, "occ_rate"), size=11, color=p.get("sub")), ft.Text(f"{occ_pct:.1f}%", size=16, weight=ft.FontWeight.BOLD, color="#22C55E")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                        ft.Column([ft.Text(tr(lang, "adr_lbl"), size=11, color=p.get("sub")), ft.Text(f"{adr_val:,.0f}", size=16, weight=ft.FontWeight.BOLD, color="#38BDF8")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                        ft.Column([ft.Text(tr(lang, "revpar_lbl"), size=11, color=p.get("sub")), ft.Text(f"{revpar_val:,.0f}", size=16, weight=ft.FontWeight.BOLD, color="#FACC15")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                    ])
                ], spacing=8)
            )

            unpaid_widgets = [ft.Container(padding=8, bgcolor="#451A03", border_radius=8, content=ft.Text(f"{u[0]} ({u[1]}): {u[2]:,.0f} {curr}", color="#FDE68A", size=12)) for u in unpaid_list]
            notes_rows = conn.execute("SELECT id, room_label, note_text, emp_name, created_at FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
            notes_widgets = [ft.Container(padding=8, bgcolor=p.get("card"), border_radius=8, content=ft.Row([ft.Text(f"{n[1]}: {n[2]} ({n[3]})", color=p.get("text"), size=12, expand=True), ft.IconButton(ft.icons.CHECK_CIRCLE_OUTLINE, icon_color="#22C55E", on_click=lambda e, nid=n[0]: resolve_note(nid))])) for n in notes_rows]
            txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 15").fetchall()
            tx_list = [ft.Container(padding=8, bgcolor=p.get("card"), border_radius=8, content=ft.Text(f"{'+' if t[1]=='income' else '-'} {t[2]:,.0f} {curr} | {t[3]} ({t[0]})", color="#22C55E" if t[1]=="income" else "#F87171", size=12)) for t in txs]

            render_screen([
                nav_header(tr(lang, "cashier_btn"), show_home),
                kpi_card,
                build_period_card(page, conn, info, p, curr, notify),

                ft.Container(padding=14, bgcolor=p.get("card"), border_radius=10, content=ft.Column([
                    ft.Text(f"{tr(lang, 'income_lbl')} {inc:,.0f} {curr}", color="#22C55E", size=16, weight=ft.FontWeight.BOLD),
                    ft.Text(f"{tr(lang, 'expense_lbl')} {exp:,.0f} {curr}", color="#F87171", size=16, weight=ft.FontWeight.BOLD),
                    ft.Divider(),
                    ft.Text(f"{tr(lang, 'net_lbl')} {net:,.0f} {curr}", color=p.get("accent"), size=18, weight=ft.FontWeight.BOLD)
                ])),
                ft.Row([
                    ft.ElevatedButton(tr(lang, "pdf_mgr"), icon=ft.icons.PICTURE_AS_PDF, bgcolor="#0284C7", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(False), expand=True),
                    ft.ElevatedButton(tr(lang, "handover_btn"), icon=ft.icons.SEND, bgcolor="#2563EB", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(True), expand=True),
                ], spacing=8),
                *unpaid_widgets,
                ft.Row([exp_amt, exp_note], spacing=8),
                ft.ElevatedButton("Add Expense / تسجيل مصروف", on_click=add_exp, width=400),
                ft.Row([note_room_tf, note_body_tf], spacing=8),
                ft.ElevatedButton("Add Note / إضافة ملاحظة", icon=ft.icons.NOTE_ADD, on_click=add_shift_note, width=400),
                *notes_widgets,
                *tx_list
            ])

        def show_gov_logs():
            p = palette()
            lang = state.get("lang", "ar")
            logs = conn.execute("SELECT room_no, guest_name, national_id, governorate, check_in_date FROM gov_logs ORDER BY id DESC LIMIT 30").fetchall()
            items = [ft.Container(padding=10, bgcolor=p.get("card"), border_radius=8, content=ft.Row([
                ft.Column([ft.Text(f"{tr(lang, 'room_prefix')} {l[0]} - {l[1]}", weight=ft.FontWeight.BOLD, color=p.get("text")), ft.Text(f"ID: {l[2]} | {l[3]} | {l[4]}", size=12, color=p.get("sub"))], expand=True),
                ft.IconButton(ft.icons.COPY, icon_color=p.get("accent"), on_click=lambda e, nid=l[2]: copy_text("ID", nid))
            ])) for l in logs]
            render_screen([
                nav_header(tr(lang, "gov_btn"), show_home),
                ft.Row([
                    ft.ElevatedButton("Today", on_click=lambda e: export_csv(1), expand=True),
                    ft.ElevatedButton("7d", on_click=lambda e: export_csv(7), expand=True),
                    ft.ElevatedButton("30d", on_click=lambda e: export_csv(30), expand=True)
                ], spacing=6),
                *(items if items else [ft.Text("No records", color=p.get("sub"))])
            ])

        def show_settings():
            lang = state.get("lang", "ar")
            h_tf = ft.TextField(label="Hotel Name / اسم الفندق", value=get_setting(conn, "hotel_name", info.get("hotel_name", "")))
            curr_dd = ft.Dropdown(label="Currency / العملة", value=get_setting(conn, "currency_code", "EGP"), options=[
                ft.dropdown.Option("EGP", "EGP - جنيه مصري"), ft.dropdown.Option("SAR", "SAR - ريال سعودي"),
                ft.dropdown.Option("AED", "AED - درهم إماراتي"), ft.dropdown.Option("USD", "USD - دولار أمريكي"),
                ft.dropdown.Option("EUR", "EUR - يورو أوروبي"), ft.dropdown.Option("KWD", "KWD - دينار كويتي"),
            ])
            tot_tf = ft.TextField(label="Total Rooms", value=str(get_setting(conn, "total_rooms", info.get("total_rooms", 38))), keyboard_type=ft.KeyboardType.NUMBER)
            perm_tf = ft.TextField(label="Permanent Rooms", value=str(get_setting(conn, "permanent_rooms", info.get("permanent_rooms", 20))), keyboard_type=ft.KeyboardType.NUMBER)
            mgr_tf = ft.TextField(label="Manager WhatsApp", value=get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", "")), keyboard_type=ft.KeyboardType.PHONE)
            g_tf = ft.TextField(label="Portal URL", value=get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "")))
            w_tf = ft.TextField(label="Registry WhatsApp", value=get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", "")))
            a_tf = ft.TextField(label="OCR API Key", value=get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
            emps = conn.execute("SELECT id, name FROM employees ORDER BY id").fetchall()
            e1 = ft.TextField(label="Staff 1", value=emps[0][1] if len(emps) > 0 else "")
            p1 = ft.TextField(label="PIN 1", password=True)
            e2 = ft.TextField(label="Staff 2", value=emps[1][1] if len(emps) > 1 else "")
            p2 = ft.TextField(label="PIN 2", password=True)

            def on_pick_logo(e: ft.FilePickerResultEvent):
                if not e.files: return
                dst = os.path.join(get_storage_dir(), "custom_logo.png")
                shutil.copyfile(next(iter(e.files)).path, dst)
                set_setting(conn, "custom_logo_path", dst)
                notify("Logo Updated!")
                show_settings()

            def backup_database(e):
                try:
                    bak_name = f"hotel_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.db"
                    shutil.copyfile(get_db_path(), os.path.join(get_storage_dir(), bak_name))
                    notify(f"Backup Saved: {bak_name}")
                except Exception as ex:
                    notify(f"Error: {ex}")

            fp_logo = ft.FilePicker(on_result=on_pick_logo)
            page.overlay.append(fp_logo)

            def save_set(e):
                set_setting(conn, "hotel_name", (h_tf.value or "").strip())
                c_code = curr_dd.value or "EGP"
                c_ar, c_en = CURRENCIES.get(c_code, ("ج.م", "EGP"))
                set_setting(conn, "currency_code", c_code)
                set_setting(conn, "currency_ar", c_ar)
                set_setting(conn, "currency_en", c_en)
                set_setting(conn, "manager_whatsapp", (mgr_tf.value or "").strip())
                set_setting(conn, "gov_portal_url", (g_tf.value or "").strip())
                set_setting(conn, "gov_whatsapp_number", (w_tf.value or "").strip())
                set_setting(conn, "ocr_api_key", (a_tf.value or "").strip())
                if (tot_tf.value or "").strip().isdigit() and (perm_tf.value or "").strip().isdigit():
                    rebuild_rooms(conn, int(tot_tf.value), int(perm_tf.value))
                if (e1.value or "").strip(): conn.execute("UPDATE employees SET name=? WHERE id=1", (e1.value.strip(),))
                if (p1.value or "").strip(): conn.execute("UPDATE employees SET pin_hash=? WHERE id=1", (hash_pw(p1.value.strip()),))
                if (e2.value or "").strip(): conn.execute("UPDATE employees SET name=? WHERE id=2", (e2.value.strip(),))
                if (p2.value or "").strip(): conn.execute("UPDATE employees SET pin_hash=? WHERE id=2", (hash_pw(p2.value.strip()),))
                conn.commit()
                apply_page_props()
                notify("Settings Saved!")
                show_home()

            render_screen([
                nav_header(tr(lang, "settings_btn"), show_home),
                ft.Row([logo_widget(60), ft.ElevatedButton("Change Logo", icon=ft.icons.IMAGE, on_click=lambda e: fp_logo.pick_files(allow_multiple=False), expand=True)], spacing=10),
                ft.ElevatedButton("Backup DB / نسخة احتياطية", icon=ft.icons.BACKUP, bgcolor="#0284C7", color="#FFFFFF", on_click=backup_database, width=400),
                h_tf, curr_dd, mgr_tf, tot_tf, perm_tf, g_tf, w_tf, a_tf, e1, p1, e2, p2,
                ft.ElevatedButton(tr(lang, "save_btn"), on_click=save_set, width=400)
            ])

        def export_csv(days=0):
            try:
                tag = f"last_{days}d" if days > 0 else "all"
                out_path = os.path.join(get_storage_dir(), f"hotel_{tag}_{date.today().isoformat()}.csv")
                q = "SELECT * FROM gov_logs" if days == 0 else f"SELECT * FROM gov_logs WHERE created_at >= '{(datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')}'"
                logs = conn.execute(q).fetchall()
                with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f)
                    w.writerow(["ID", "Room", "Name", "ID/Passport", "Birth", "Gender", "Gov/Country", "Address", "Job", "Nat/Rel", "Phone", "CheckIn", "Staff", "Status", "Created"])
                    w.writerows(logs)
                txt = "\n".join([f"Room {r[1]} | {r[2]} | {r[3]} | {r[11]}" for r in logs[:30]])
                if txt:
                    page.set_clipboard(txt)
                    page.launch_url(f"whatsapp://send?text={urllib.parse.quote(txt)}")
                notify("CSV Exported!")
            except Exception as ex:
                notify(f"Error: {ex}")

        show_login()
    except Exception:
        page.clean()
        page.add(ft.Text("App Error: " + traceback.format_exc(), color="red", selectable=True))
        page.update()

ft.app(target=main)

