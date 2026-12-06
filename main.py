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

                grid.controls.append(ft.Container(
                    bgcolor=bg_c, border_radius=10, padding=7,
                    border=ft.border.all(2, "#FACC15") if (rem > 0 and not locked) else None,
                    on_click=lambda e, num=r_no: handle_room_click(num),
