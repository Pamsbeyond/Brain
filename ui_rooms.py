import flet as ft
from datetime import datetime
from db import (
    get_setting, add_room_charge, get_room_charges,
    get_room_charges_total, delete_room_charge, clear_room_charges
)
from lang import tr

try:
    from tools import (
        parse_egyptian_id, extract_id_from_image, extract_id_back_from_image,
        extract_passport_from_image, format_gov_record, build_whatsapp_url
    )
except Exception:
    parse_egyptian_id = lambda x: {}
    extract_id_from_image = lambda p, k="": {"ok": False}
    extract_id_back_from_image = lambda p, k="": {"ok": False}
    extract_passport_from_image = lambda p, k="": {"ok": False}
    format_gov_record = lambda *a: ""
    build_whatsapp_url = lambda p, m: "whatsapp://send?text="

def open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no):
    lang = state.get("lang", "ar")
    curr = get_setting(conn, "currency_en" if lang == "en" else "currency_ar", "EGP" if lang == "en" else "ج.م")

    r = conn.execute("""SELECT room_type, status, guest_name, national_id, phone, address, job, religion,
        check_in_date, rate, paid, notes, room_label, floor_name FROM rooms WHERE room_no=?""", (room_no,)).fetchone()
    r_type, r_status, r_name, r_nid, r_phone, r_addr, r_job, r_rel, r_checkin, r_rate, r_paid, r_notes, r_label, r_floor = r

    disp_label = (r_label or "").strip() or f"{tr(lang, 'room_prefix')} {room_no}"
    disp_floor = (r_floor or "").strip() or tr(lang, "floor_default")
    prev_paid = float(r_paid or 0)
    init_rate = float(r_rate or 0)
    extra_total = get_room_charges_total(conn, room_no)
    rem_amount = max(0.0, (init_rate + extra_total) - prev_paid)

    label_tf = ft.TextField(label=tr(lang, "unit_name"), value=disp_label, expand=True)
    floor_tf = ft.TextField(label=tr(lang, "floor_name"), value=disp_floor, expand=True)

    status_dd = ft.Dropdown(label=tr(lang, "unit_status"), value=r_status, options=[
        ft.dropdown.Option("vacant", tr(lang, "f_vacant")),
        ft.dropdown.Option("occupied", tr(lang, "st_occ")),
        ft.dropdown.Option("cleaning", tr(lang, "st_clean_maint")),
    ])
    name_tf = ft.TextField(label=tr(lang, "guest_name"), value=r_name or "", expand=True)
    nid_tf = ft.TextField(label=tr(lang, "id_pass"), value=r_nid or "", expand=True)
    phone_tf = ft.TextField(label=tr(lang, "phone"), value=r_phone or "", keyboard_type=ft.KeyboardType.PHONE, expand=True)
    addr_tf = ft.TextField(label=tr(lang, "address"), value=r_addr or "", expand=True)
    job_tf = ft.TextField(label=tr(lang, "job"), value=r_job or "", expand=True)
    rel_tf = ft.TextField(label=tr(lang, "nat_rel"), value=r_rel or "", expand=True)

    rem_label = ft.Text(
        f"{tr(lang, 'rem_room')} {rem_amount:,.0f} {curr}",
        color="#F59E0B" if rem_amount > 0 else "#22C55E",
        size=15, weight=ft.FontWeight.BOLD
    )

    def recalc_rem(e=None):
        try:
            rt = float(rate_tf.value or 0)
            pd = float(paid_tf.value or 0)
            ext = get_room_charges_total(conn, room_no)
            rm = max(0.0, (rt + ext) - pd)
            rem_label.value = f"{tr(lang, 'rem_room')} {rm:,.0f} {curr}"
            rem_label.color = "#F59E0B" if rm > 0 else "#22C55E"
            page.update()
        except ValueError:
            pass

    rate_tf = ft.TextField(label=tr(lang, "rate_lbl"), value=str(init_rate), keyboard_type=ft.KeyboardType.NUMBER, on_change=recalc_rem, expand=True)
    paid_tf = ft.TextField(label=tr(lang, "paid_lbl"), value=str(prev_paid), keyboard_type=ft.KeyboardType.NUMBER, on_change=recalc_rem, expand=True)
    notes_tf = ft.TextField(label=tr(lang, "notes_lbl"), value=r_notes or "")
    send_to_cashier_cb = ft.Checkbox(label=tr(lang, "send_cashier_cb"), value=False)

    srv_cat_dd = ft.Dropdown(
        value="drinks", expand=True,
        options=[
            ft.dropdown.Option("drinks", tr(lang, "cat_drinks")),
            ft.dropdown.Option("spa", tr(lang, "cat_spa")),
            ft.dropdown.Option("facilities", tr(lang, "cat_facilities")),
        ]
    )
    srv_item_tf = ft.TextField(label=tr(lang, "srv_name"), expand=True)
    srv_price_tf = ft.TextField(label=tr(lang, "srv_price"), keyboard_type=ft.KeyboardType.NUMBER, width=100)

    def handle_add_service(e):
        item_n = (srv_item_tf.value or "").strip()
        try:
            pr = float(srv_price_tf.value or 0)
        except ValueError:
            pr = 0.0
        if not item_n or pr <= 0:
            return notify("أدخل اسم الخدمة والسعر / Enter service & price")
        add_room_charge(conn, room_no, srv_cat_dd.value, item_n, pr, state.get("active_emp") or "", datetime.now().strftime("%Y-%m-%d %H:%M"))
        notify(f"+ {item_n} ({pr:,.0f} {curr})")
        open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no)

    def handle_del_service(cid):
        delete_room_charge(conn, cid)
        open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no)

    charges_rows = get_room_charges(conn, room_no)
    charges_widgets = [
        ft.Row([
            ft.Text(f"• [{c[1]}] {c[2]}: {c[3]:,.0f} {curr}", size=12, color=p.get("text"), expand=True),
            ft.IconButton(ft.icons.DELETE_OUTLINE, icon_color="#EF4444", icon_size=18, on_click=lambda e, cid=c[0]: handle_del_service(cid))
        ], spacing=4)
        for c in charges_rows
    ]

    services_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, p.get("border")),
        content=ft.Column([
            ft.Text(f"🛎️ {tr(lang, 'services_title')}", weight=ft.FontWeight.BOLD, color=p.get("accent"), size=14),
            ft.Row([srv_cat_dd], spacing=6),
            ft.Row([srv_item_tf, srv_price_tf], spacing=6),
            ft.ElevatedButton(tr(lang, "add_srv_btn"), icon=ft.icons.ADD_SHOPPING_CART, on_click=handle_add_service, width=400),
            *charges_widgets,
            ft.Text(f"{tr(lang, 'srv_total')} {extra_total:,.0f} {curr}", weight=ft.FontWeight.BOLD, color="#38BDF8", size=13)
        ], spacing=6)
    )

    def on_ocr_front(e: ft.FilePickerResultEvent):
        if not e.files: return
        notify("Scanning ID Front... / جاري قراءة وجه البطاقة...")
        res = extract_id_from_image(next(iter(e.files)).path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            nid_tf.value = res.get("nid") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            addr_tf.value = res.get("address") or addr_tf.value
            page.update()
            notify("Done / تم الاستخراج")
        else:
            notify(f"Error: {res.get('text', '')}")

    def on_ocr_back(e: ft.FilePickerResultEvent):
        if not e.files: return
        notify("Scanning ID Back... / جاري قراءة ظهر البطاقة...")
        res = extract_id_back_from_image(next(iter(e.files)).path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            job_tf.value = res.get("job") or job_tf.value
            rel_tf.value = res.get("religion") or rel_tf.value
            page.update()
            notify("Done / تم الاستخراج")
        else:
            notify(f"Error: {res.get('text', '')}")

    def on_ocr_passport(e: ft.FilePickerResultEvent):
        if not e.files: return
        notify("Scanning Global Passport/ID... / جاري قراءة الجواز الدولي...")
        res = extract_passport_from_image(next(iter(e.files)).path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            nid_tf.value = res.get("passport_no") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            rel_tf.value = res.get("nationality") or rel_tf.value
            if res.get("nationality") and not addr_tf.value:
                addr_tf.value = res.get("nationality")
            page.update()
            notify("Passport/ID Extracted! / تم استخراج البيانات!")
        else:
            notify(f"Error: {res.get('text', '')}")

    fp_front = ft.FilePicker(on_result=on_ocr_front)
    fp_back = ft.FilePicker(on_result=on_ocr_back)
    fp_pass = ft.FilePicker(on_result=on_ocr_passport)
    page.overlay.extend([fp_front, fp_back, fp_pass])

    def save_room(e):
        try:
            rate_val = float(rate_tf.value or 0)
            total_paid = 0.0 if status_dd.value == "vacant" else float(paid_tf.value or 0)
        except ValueError:
            return notify("Invalid numbers / أدخل أرقاماً صحيحة")

        new_label = (label_tf.value or "").strip() or f"{tr(lang, 'room_prefix')} {room_no}"
        new_floor = (floor_tf.value or "").strip() or tr(lang, "floor_default")
        added_cash = max(0.0, total_paid - prev_paid)
        now_str = datetime.now().strftime("%Y-%m-%d %I:%M %p")
        checkin = "" if status_dd.value == "vacant" else (r_checkin or now_str)
        nid_clean = (nid_tf.value or "").strip()
        name_clean = (name_tf.value or "").strip()
        note_clean = (notes_tf.value or "").strip()
        ext_now = get_room_charges_total(conn, room_no)

        conn.execute("""UPDATE rooms SET status=?, guest_name=?, national_id=?, phone=?, address=?, job=?, religion=?,
            check_in_date=?, rate=?, paid=?, notes=?, room_label=?, floor_name=? WHERE room_no=?""",
            (status_dd.value, name_clean, nid_clean, (phone_tf.value or "").strip(),
             (addr_tf.value or "").strip(), (job_tf.value or "").strip(), (rel_tf.value or "").strip(),
             checkin, rate_val, total_paid, note_clean, new_label, new_floor, room_no))

        if added_cash > 0:
            rem_after = max(0.0, (rate_val + ext_now) - total_paid)
            rem_txt = f" ({tr(lang, 'rem_badge')} {rem_after:,.0f})" if rem_after > 0 else ""
