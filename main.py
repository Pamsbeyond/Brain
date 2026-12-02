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
