import sys, types, os, traceback, csv, shutil, urllib.parse, threading
from datetime import datetime, date, timedelta

if "certifi" not in sys.modules:
    _c = types.ModuleType("certifi")
    _c.where = lambda: ""
    sys.modules["certifi"] = _c

import flet as ft
from db import (
    init_db, load_info, get_setting, set_setting, hash_pw,
    get_storage_dir, get_device_code, check_activation, rebuild_rooms,
    get_logo_path, get_room_charges_total, get_db_path, push_sync, pull_sync 
)
from ui_rooms import open_room_screen
from tools import generate_shift_pdf, build_whatsapp_url
from lang import tr
from reports import open_cashier_screen
 
CURRENCIES = {
    "EGP": ("ج.م", "EGP"), "SAR": ("ر.س", "SAR"), "AED": ("د.إ", "AED"),
    "USD": ("$", "USD"), "EUR": ("€", "EUR"), "KWD": ("د.ك", "KWD"),
}

def main(page: ft.Page):
    try:
        conn = init_db()
        info = load_info()
        saved_emp = get_setting(conn, "saved_emp", "") or None
        state = {
            "theme": get_setting(conn, "theme", "navy"),
            "lang": get_setting(conn, "lang", "ar"),
            "active_emp": saved_emp,
            "filter": "all"
        }

        # تسجيل وقت بدء الفترة التجريبية (48 ساعة)
        if not get_setting(conn, "demo_start", ""):
            set_setting(conn, "demo_start", datetime.now().isoformat())

        def get_demo_remaining():
            try:
                st_dt = datetime.fromisoformat(get_setting(conn, "demo_start", datetime.now().isoformat()))
                end_dt = st_dt + timedelta(hours=48)
                rem = end_dt - datetime.now()
                if rem.total_seconds() <= 0:
                    return 0, "انتهت الفترة التجريبية"
                hrs = int(rem.total_seconds() // 3600)
                mins = int((rem.total_seconds() % 3600) // 60)
                return rem.total_seconds(), f"متبقي في النسخة التجريبية: {hrs} ساعة و {mins} دقيقة"
            except Exception:
                return 3600, "نسخة تجريبية"

        def get_curr():
            lang = state.get("lang", "ar")
            return get_setting(conn, "currency_en" if lang == "en" else "currency_ar", "EGP" if lang == "en" else "ج.م")

        def apply_page_props():
            lang = state.get("lang", "ar")
            page.title = str(get_setting(conn, "hotel_name", info.get("hotel_name", tr(lang, "app_title"))))
            page.rtl = (lang == "ar")
            page.theme_mode = ft.ThemeMode.LIGHT if state.get("theme") == "light" else ft.ThemeMode.DARK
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
                notify(f"تم النسخ: {label}")
            else:
                notify(f"فارغ: {label}")

        def palette():
            if state.get("theme") == "light":
                return {"bg": "#F1F5F9", "card": "#FFFFFF", "border": "#CBD5E1", "text": "#0F172A", "sub": "#64748B", "accent": "#0284C7"}
            return {"bg": "#0B1120", "card": "#1E293B", "border": "#334155", "text": "#F8FAFC", "sub": "#94A3B8", "accent": "#38BDF8"}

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
            rem_sec, _ = get_demo_remaining()
            key_tf = ft.TextField(label=tr(lang, "enter_key"), text_align=ft.TextAlign.CENTER)

            def do_activate(e):
                if check_activation(conn, key_tf.value):
                    notify(tr(lang, "act_success"))
                    show_login()
                else:
                    notify(tr(lang, "act_fail"))

            btns = [ft.ElevatedButton(tr(lang, "activate_now"), icon=ft.icons.VERIFIED, on_click=do_activate, width=300, height=45)]
            if rem_sec > 0:
                btns.append(ft.OutlinedButton(tr(lang, "continue_demo"), icon=ft.icons.PLAY_ARROW, on_click=lambda e: show_login(), width=300, height=42))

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
                        key_tf, *btns
                    ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
            ])
        def show_login():
            if not check_activation(conn):
                rem_sec, _ = get_demo_remaining()
                if rem_sec <= 0:
                    show_activation()
                    return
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
                    set_setting(conn, "saved_emp", sel.get("data")[1])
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
            rem_sec, rem_txt = get_demo_remaining()
            if not is_act and rem_sec <= 0:
                show_activation()
                return

            rows = conn.execute("SELECT room_no, room_type, status, guest_name, room_label, floor_name, rate, paid FROM rooms ORDER BY room_no").fetchall()
            filtered = [r for r in rows if state.get("filter") == "all" or r[2] == state.get("filter")]
            tot_cnt = max(1, len(rows))
            vac_cnt = sum(1 for r in rows if r[2] == "vacant")
            occ_cnt = sum(1 for r in rows if r[2] == "occupied")
            occ_pct = int((occ_cnt / tot_cnt) * 100)

            kpi_strip = ft.Row([
                ft.Container(
                    padding=10, bgcolor=p.get("card"), border_radius=12, border=ft.border.all(1, p.get("border")), expand=True,
                    content=ft.Column([
                        ft.Text("نسبة الإشغال", size=11, color=p.get("sub")),
                        ft.Text(f"{occ_pct}%", size=18, weight=ft.FontWeight.BOLD, color="#38BDF8")
                    ], spacing=2)
                ),
                ft.Container(
                    padding=10, bgcolor=p.get("card"), border_radius=12, border=ft.border.all(1, p.get("border")), expand=True,
                    content=ft.Column([
                        ft.Text("غرف متاحة", size=11, color=p.get("sub")),
                        ft.Text(f"{vac_cnt} / {tot_cnt}", size=18, weight=ft.FontWeight.BOLD, color="#22C55E")
                    ], spacing=2)
                ),
            ], spacing=8)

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
                    bgcolor=p.get("card"), border_radius=14, padding=10,
                    border=ft.border.all(1.5, "#FACC15" if (rem > 0 and not locked) else bg_c),
                    on_click=lambda e, num=r_no: handle_room_click(num),
                    content=ft.Column([
                        ft.Row([
                            ft.Container(width=9, height=9, bgcolor=bg_c, border_radius=5),
                            ft.Text(lbl, size=10, weight=ft.FontWeight.BOLD, color=bg_c)
                        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        ft.Text(unit_title[:13], size=15, weight=ft.FontWeight.BOLD, color=p.get("text"), max_lines=1),
                        ft.Text(rem_badge, size=11, color="#FACC15" if rem > 0 else p.get("sub"), max_lines=1)
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, spacing=4)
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
                        ft.Icon(ft.icons.TIMER, color="#FDE68A", size=18),
                        ft.Text(f"{rem_txt} (3 غرف فقط)", color="#FDE68A", size=11, weight=ft.FontWeight.BOLD, expand=True)
                    ])
                )]
            page.navigation_bar = ft.NavigationBar(
                bgcolor=p.get("card"),
                selected_index=0,
                on_change=lambda e: [show_home, show_cashier, show_gov_logs, show_settings][e.control.selected_index](),
                destinations=[
                    ft.NavigationDestination(icon=ft.icons.GRID_VIEW_ROUNDED, label="الغرف"),
                    ft.NavigationDestination(icon=ft.icons.ACCOUNT_BALANCE_WALLET_ROUNDED, label="الكاشير"),
                    ft.NavigationDestination(icon=ft.icons.SHIELD_ROUNDED, label="السجل"),
                    ft.NavigationDestination(icon=ft.icons.TUNE_ROUNDED, label="الإعدادات"),
                ]
            )
            render_screen([
                ft.Row([
                    logo_widget(34),
                    ft.Text(f"{tr(lang, 'welcome')} {state.get('active_emp')}", size=15, weight=ft.FontWeight.BOLD, color=p.get("text"), expand=True),
                    ft.TextButton(tr(lang, "lang_btn"), on_click=lambda e: toggle_lang(show_home)),
                    ft.IconButton(ft.icons.BRIGHTNESS_6, icon_color=p.get("accent"), on_click=toggle_theme),
                    ft.IconButton(ft.icons.LOGOUT, icon_color="#EF4444", on_click=lambda e: show_login())
                ]),
                *demo_banner,
                 kpi_strip,
                ft.Row([
                    ft.TextButton(tr(lang, "f_all"), on_click=lambda e: set_f("all")),
                    ft.TextButton(tr(lang, "f_vacant"), on_click=lambda e: set_f("vacant")),
                    ft.TextButton(tr(lang, "f_occupied"), on_click=lambda e: set_f("occupied")),
                    ft.TextButton(tr(lang, "f_cleaning"), on_click=lambda e: set_f("cleaning"))
                ], alignment=ft.MainAxisAlignment.SPACE_AROUND),
                ft.Row([
                ft.ElevatedButton("⬆️ رفع تحديث (استقبال)", on_click=lambda e: notify(push_sync(conn)[1]), expand=True),
                ft.ElevatedButton("⬇️ تحديث الشاشة (مدير)", on_click=lambda e: (notify(pull_sync(conn)[1]), show_home()), expand=True)
            ], spacing=8), 
                grid
            ])

        def show_cashier():
            open_cashier_screen(page, conn, info, state, palette(), get_curr(), notify, render_screen, nav_header, show_home)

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
            p = palette()
            lang = state.get("lang", "ar")
            h_tf = ft.TextField(label="Hotel Name / اسم الفندق", value=get_setting(conn, "hotel_name", info.get("hotel_name", "")))
            curr_dd = ft.Dropdown(label="Currency / العملة", value=get_setting(conn, "currency_code", "EGP"), options=[
                ft.dropdown.Option("EGP", "EGP - جنيه مصري"), ft.dropdown.Option("SAR", "SAR - ريال سعودي"),
                ft.dropdown.Option("AED", "AED - درهم إماراتي"), ft.dropdown.Option("USD", "USD - دولار أمريكي"),
                ft.dropdown.Option("EUR", "EUR - يورو أوروبي"), ft.dropdown.Option("KWD", "KWD - دينار كويتي"),
            ])
            tot_tf = ft.TextField(label="Total Rooms / إجمالي الغرف", value=str(get_setting(conn, "total_rooms", info.get("total_rooms", 38))), keyboard_type=ft.KeyboardType.NUMBER)
            perm_tf = ft.TextField(label="Permanent Rooms / الغرف الدائمة", value=str(get_setting(conn, "permanent_rooms", info.get("permanent_rooms", 20))), keyboard_type=ft.KeyboardType.NUMBER)
            mgr_tf = ft.TextField(label="Manager WhatsApp / واتساب المدير", value=get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", "")), keyboard_type=ft.KeyboardType.PHONE)
            sync_tf = ft.TextField(label="كود ربط الأجهزة (مثال: hotel123)", value=get_setting(conn, "sync_code", ""))
            g_tf = ft.TextField(label="Portal URL", value=get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "")))
            w_tf = ft.TextField(label="Registry WhatsApp", value=get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", "")))
            a_tf = ft.TextField(label="OCR API Key", value=get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "K8559113771752988957")))
            emps = conn.execute("SELECT id, name FROM employees ORDER BY id").fetchall()
            e1 = ft.TextField(label="Staff 1 / موظف 1", value=emps[0][1] if len(emps) > 0 else "")
            p1 = ft.TextField(label="PIN 1 (اتركه فارغاً لعدم التغيير)", password=True)
            e2 = ft.TextField(label="Staff 2 / موظف 2", value=emps[1][1] if len(emps) > 1 else "")
            p2 = ft.TextField(label="PIN 2 (اتركه فارغاً لعدم التغيير)", password=True)

            def on_pick_logo(e: ft.FilePickerResultEvent):
                if not e.files: return
                dst = os.path.join(get_storage_dir(), "custom_logo.png")
                shutil.copyfile(next(iter(e.files)).path, dst)
                set_setting(conn, "custom_logo_path", dst)
                notify("تم تحديث الشعار!")
                show_settings()

            fp_logo = ft.FilePicker(on_result=on_pick_logo)
            page.overlay.append(fp_logo)

            def get_pc_link():
                import socket
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s.connect(("8.8.8.8", 80))
                    ip = s.getsockname()[0]
                    s.close()
                    return f"http://{ip}:8550"
                except Exception:
                    return "http://127.0.0.1:8550"
      
            def start_pc_mode(e):
                notify("جاري تحويل التطبيق لوضع الكمبيوتر... افتح الرابط في المتصفح")
                ft.app(target=main, view=ft.AppView.WEB_BROWSER, host="0.0.0.0", port=8550)

            def backup_database(e):
                try:
                    bak_name = f"hotel_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.db"
                    bak_path = os.path.join(get_storage_dir(), bak_name)
                    shutil.copyfile(get_db_path(), bak_path)
                    page.set_clipboard(bak_path)
                    notify(f"تم حفظ النسخة في التنزيلات: {bak_name}")
                    page.launch_url("https://drive." + "google.com")
                except Exception as ex:
                    notify(f"خطأ: {ex}")

            def save_set(e):
                set_setting(conn, "hotel_name", (h_tf.value or "").strip())
                c_code = curr_dd.value or "EGP"
                c_ar, c_en = CURRENCIES.get(c_code, ("ج.م", "EGP"))
                set_setting(conn, "sync_code", (sync_tf.value or "").strip())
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
                notify("تم حفظ الإعدادات بنجاح!")
                show_home()
            pc_url = get_pc_link()
            render_screen([
                nav_header(tr(lang, "settings_btn"), show_home),
                ft.Row([logo_widget(60), ft.ElevatedButton("تغيير الشعار / Logo", icon=ft.icons.IMAGE, on_click=lambda e: fp_logo.pick_files(allow_multiple=False), expand=True)], spacing=10),
                ft.Container(
                    padding=10, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("accent")),
                    content=ft.Column([
                        ft.Text("☁️ النسخ الاحتياطي و Google Drive", weight=ft.FontWeight.BOLD, color=p.get("accent")),
                        ft.ElevatedButton("حفظ نسخة وفتح تطبيق Drive", icon=ft.icons.CLOUD_UPLOAD, bgcolor="#16A34A", color="#FFFFFF", on_click=backup_database, width=400),
                        ft.Divider(),
                        ft.Text("💻 رابط الكمبيوتر (افتحه من متصفح الكمبيوتر):", weight=ft.FontWeight.BOLD, color=p.get("text"), size=12),
                        ft.Row([
                            ft.Text(pc_url, size=14, weight=ft.FontWeight.BOLD, color="#38BDF8", expand=True),
                            ft.IconButton(ft.icons.COPY, icon_color=p.get("accent"), on_click=lambda e: copy_text("رابط الكمبيوتر", pc_url))
                       ]),
                       ft.ElevatedButton("تشغيل سيرفر الكمبيوتر الآن", icon=ft.icons.COMPUTER, bgcolor="#0284C7", color="#FFFFFF", on_click=start_pc_mode, width=400)
                    ], spacing=6)

                ),
                h_tf, curr_dd, mgr_tf, sync_tf, tot_tf, perm_tf, g_tf, w_tf, a_tf, e1, p1, e2, p2,
                ft.ElevatedButton(tr(lang, "save_btn"), icon=ft.icons.SAVE, bgcolor="#22C55E", color="#FFFFFF", on_click=save_set, width=400, height=45)
            ])

        def export_csv(days=0):
            try:
                curr = get_curr()
                h_name = get_setting(conn, "hotel_name", info.get("hotel_name", "الفندق"))
                title_lbl = "تقرير اليوم" if days == 1 else ("التقرير الأسبوعي (7 أيام)" if days == 7 else ("التقرير الشهري (30 يوماً)" if days == 30 else "التقرير الشامل الكامل"))
                
                occ_rooms = conn.execute("SELECT room_no, room_label, guest_name, national_id, phone, address, job, check_in_date, rate, paid FROM rooms WHERE status='occupied' ORDER BY room_no").fetchall()
                tot_rate, tot_srv, tot_paid, tot_rem = 0.0, 0.0, 0.0, 0.0
                rooms_txt = []

                for r_no, r_lbl, g_n, nid, ph, addr, jb, chk, rt, pd in occ_rooms:
                    rt, pd = float(rt or 0), float(pd or 0)
                    srvs = conn.execute("SELECT item_name, price FROM room_charges WHERE room_no=?", (r_no,)).fetchall()
                    srv_sum = sum(float(s[1] or 0) for s in srvs)
                    srv_det = "، ".join([f"{s[0]}({float(s[1]):,.0f})" for s in srvs]) or "لا يوجد"
                    tot = rt + srv_sum
                    rm = max(0.0, tot - pd)
                    tot_rate += rt
                    tot_srv += srv_sum
                    tot_paid += pd
                    tot_rem += rm
                    u_name = (r_lbl or "").strip() or f"غرفة {r_no}"
                    rooms_txt.append(
                        f"🏠 *{u_name}* | النزيل: *{g_n or '-'}*\n"
                        f"   📞 هاتف: {ph or '-'} | 🆔 {nid or '-'}\n"
                        f"   📍 عنوان: {addr or '-'} | 💼 عمل: {jb or '-'}\n"
                        f"   🛎️ خدمات: {srv_det}\n"
                        f"   💵 إقامة: {rt:,.0f} + خدمات: {srv_sum:,.0f} = *{tot:,.0f} {curr}*\n"
                        f"   ✅ مدفوع: {pd:,.0f} | ⚠️ *متبقي: {rm:,.0f} {curr}*"
                    )

                q_tx = "SELECT kind, amount FROM transactions" if days == 0 else f"SELECT kind, amount FROM transactions WHERE created_at >= '{(datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')}'"
                txs = conn.execute(q_tx).fetchall()
                inc_sum = sum(float(t[1] or 0) for t in txs if t[0] == "income")
                exp_sum = sum(float(t[1] or 0) for t in txs if t[0] == "expense")

                report_msg = (
                    f"📊 *{h_name} - {title_lbl}*\n"
                    f"📅 التاريخ: {datetime.now().strftime('%Y-%m-%d %I:%M %p')}\n"
                    f"━━━━━━━━━━━━━━\n"
                    f"🏨 *الغرف المشغولة ({len(occ_rooms)} غرفة):*\n\n"
                    + ("\n\n".join(rooms_txt) if rooms_txt else "لا توجد غرف مشغولة حالياً") +
                    f"\n━━━━━━━━━━━━━━\n"
                    f"💰 *ملخص الحسابات والإجماليات:*\n"
                    f"• إجمالي الإقامة: *{tot_rate:,.0f} {curr}*\n"
                    f"• إجمالي الخدمات: *{tot_srv:,.0f} {curr}*\n"
                    f"• إجمالي المدفوع بالغرف: *{tot_paid:,.0f} {curr}*\n"
                    f"⚠️ *إجمالي المتبقي بالخارج:* *{tot_rem:,.0f} {curr}*\n"
                    f"• وارد الكاشير بالفترة: *{inc_sum:,.0f} {curr}*\n"
                    f"• مصروفات الفترة: *{exp_sum:,.0f} {curr}*\n"
                    f"💎 *صافي الخزينة:* *{(inc_sum - exp_sum):,.0f} {curr}*"
                )

                page.set_clipboard(report_msg)
                mgr_wa = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
                page.launch_url(build_whatsapp_url(mgr_wa, report_msg))
                notify("✅ تم تجهيز التقرير الشامل المفصل وفتح واتساب!")
                             
            except Exception as ex:
                notify(f"Error: {ex}")

        if state.get("active_emp"):
            show_home()
        else:
            show_login()

    except Exception:
        page.clean()
        page.add(ft.Text("App Error: " + traceback.format_exc(), color="red", selectable=True))
        page.update()

if __name__ == "__main__":
    if "--web" in sys.argv:
        ft.app(target=main, view=ft.AppView.WEB_BROWSER, host="0.0.0.0", port=8550)
    else:
        ft.app(target=main)



