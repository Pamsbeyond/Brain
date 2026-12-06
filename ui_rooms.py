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

    srv_cat_dd = ft.Dropdown(value="drinks", expand=True, options=[
        ft.dropdown.Option("drinks", tr(lang, "cat_drinks")),
        ft.dropdown.Option("spa", tr(lang, "cat_spa")),
        ft.dropdown.Option("facilities", tr(lang, "cat_facilities")),
    ])
    srv_item_tf = ft.TextField(label=tr(lang, "srv_name"), expand=True)
    srv_price_tf = ft.TextField(label=tr(lang, "srv_price"), keyboard_type=ft.KeyboardType.NUMBER, width=100)

    def handle_add_service(e):
        item_n = (srv_item_tf.value or "").strip()
        try:
            pr = float(srv_price_tf.value or 0)
        except ValueError:
            pr = 0.0
        if not item_n or pr <= 0:
            return notify("Enter service & price")
        add_room_charge(conn, room_no, srv_cat_dd.value, item_n, pr, state.get("active_emp") or "", datetime.now().strftime("%Y-%m-%d %H:%M"))
        notify(f"+ {item_n} ({pr:,.0f} {curr})")
        open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no)

    def handle_del_service(cid):
        delete_room_charge(conn, cid)
        open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no)

    charges_rows = get_room_charges(conn, room_no)
    charges_widgets = [
        ft.Row([
            ft.Text(f"- [{c[1]}] {c[2]}: {c[3]:,.0f} {curr}", size=12, color=p.get("text"), expand=True),
            ft.IconButton(ft.icons.DELETE_OUTLINE, icon_color="#EF4444", icon_size=18, on_click=lambda e, cid=c[0]: handle_del_service(cid))
        ], spacing=4)
        for c in charges_rows
    ]

    services_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, p.get("border")),
        content=ft.Column([
            ft.Text(tr(lang, "services_title"), weight=ft.FontWeight.BOLD, color=p.get("accent"), size=14),
            ft.Row([srv_cat_dd], spacing=6),
            ft.Row([srv_item_tf, srv_price_tf], spacing=6),
            ft.ElevatedButton(tr(lang, "add_srv_btn"), icon=ft.icons.ADD_SHOPPING_CART, on_click=handle_add_service, width=400),
            *charges_widgets,
            ft.Text(f"{tr(lang, 'srv_total')} {extra_total:,.0f} {curr}", weight=ft.FontWeight.BOLD, color="#38BDF8", size=13)
        ], spacing=6)
    )
    def on_ocr_front(e: ft.FilePickerResultEvent):
        if not e.files:
            return
        notify("Scanning ID Front...")
        res = extract_id_from_image(next(iter(e.files)).path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            nid_tf.value = res.get("nid") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            addr_tf.value = res.get("address") or addr_tf.value
            page.update()
            notify("Done")
        else:
            notify(f"Error: {res.get('text', '')}")

    def on_ocr_back(e: ft.FilePickerResultEvent):
        if not e.files:
            return
        notify("Scanning ID Back...")
        res = extract_id_back_from_image(next(iter(e.files)).path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            job_tf.value = res.get("job") or job_tf.value
            rel_tf.value = res.get("religion") or rel_tf.value
            page.update()
            notify("Done")
        else:
            notify(f"Error: {res.get('text', '')}")

    def on_ocr_passport(e: ft.FilePickerResultEvent):
        if not e.files:
            return
        notify("Scanning Global Passport/ID...")
        res = extract_passport_from_image(next(iter(e.files)).path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            nid_tf.value = res.get("passport_no") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            rel_tf.value = res.get("nationality") or rel_tf.value
            if res.get("nationality") and not addr_tf.value:
                addr_tf.value = res.get("nationality")
            page.update()
            notify("Passport/ID Extracted!")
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
            return notify("Invalid numbers")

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
            conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                (state.get("active_emp"), "income", added_cash, room_no, f"{new_label} - {name_clean}{rem_txt}", datetime.now().strftime("%Y-%m-%d %H:%M")))

        if send_to_cashier_cb.value and note_clean:
            conn.execute("INSERT INTO shift_notes (emp_name, room_label, note_text, created_at) VALUES (?,?,?,?)",
                (state.get("active_emp") or "", f"{new_label} ({new_floor})", note_clean, datetime.now().strftime("%Y-%m-%d %H:%M")))

        if status_dd.value == "occupied" and nid_clean:
            parsed = parse_egyptian_id(nid_clean) or {}
            conn.execute("""INSERT INTO gov_logs (room_no, guest_name, national_id, birth_date, gender, governorate,
                address, job, religion, phone, check_in_date, emp_name, synced_status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (room_no, name_clean, nid_clean, parsed.get("birth_date", ""), parsed.get("gender", ""),
                 parsed.get("governorate", (rel_tf.value or "Passport/Other")), (addr_tf.value or "").strip(), (job_tf.value or "").strip(),
                 (rel_tf.value or "").strip(), (phone_tf.value or "").strip(), checkin, state.get("active_emp") or "",
                 "Auto", datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        notify("Saved!")
        show_home()

    def checkout_room(e):
        out_time = f"Check-out: {datetime.now().strftime('%Y-%m-%d %I:%M %p')}"
        clear_room_charges(conn, room_no)
        conn.execute("UPDATE rooms SET status='cleaning', guest_name='', national_id='', phone='', address='', job='', religion='', check_in_date='', paid=0, notes=? WHERE room_no=?", (out_time, room_no))
        conn.commit()
        notify("Checked out!")
        show_home()

    gov_url = get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "https://digital.gov.eg"))
    wa_num = get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", ""))

    def rec_txt():
        parsed = parse_egyptian_id(nid_tf.value) or {}
        full_unit = f"{label_tf.value} - {floor_tf.value}"
        return format_gov_record(full_unit, name_tf.value, nid_tf.value, addr_tf.value, phone_tf.value,
            r_checkin or datetime.now().strftime("%Y-%m-%d %I:%M %p"), parsed.get("governorate", rel_tf.value), parsed.get("birth_date", ""),
            parsed.get("gender", ""), job_tf.value, rel_tf.value)

    finance_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, p.get("border")),
        content=ft.Column([ft.Row([rate_tf, paid_tf], spacing=8), rem_label], spacing=8)
    )

    render_screen([
        nav_header(f"{disp_label} | {disp_floor}", show_home),
        ft.Row([label_tf, floor_tf], spacing=8),
        ft.Row([
            ft.ElevatedButton(tr(lang, "scan_front"), icon=ft.icons.CAMERA_ALT, on_click=lambda e: fp_front.pick_files(allow_multiple=False), expand=True),
            ft.ElevatedButton(tr(lang, "scan_back"), icon=ft.icons.FLIP_CAMERA_ANDROID, on_click=lambda e: fp_back.pick_files(allow_multiple=False), expand=True),
            ft.ElevatedButton(tr(lang, "scan_pass"), icon=ft.icons.AIRPLANE_TICKET, on_click=lambda e: fp_pass.pick_files(allow_multiple=False), expand=True),
        ], spacing=6),
        status_dd,
        ft.Row([name_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text(tr(lang, "guest_name"), name_tf.value))]),
        ft.Row([nid_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text("ID", nid_tf.value))]),
        ft.Row([phone_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text(tr(lang, "phone"), phone_tf.value))]),
        ft.Row([addr_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text(tr(lang, "address"), addr_tf.value))]),
        ft.Row([job_tf, rel_tf], spacing=8),
        services_card,
        finance_card,
        notes_tf,
        send_to_cashier_cb,
        ft.Row([
            ft.ElevatedButton(tr(lang, "save_btn"), icon=ft.icons.SAVE, bgcolor="#16A34A", color="#FFFFFF", on_click=save_room, expand=True),
            ft.ElevatedButton(tr(lang, "checkout_btn"), icon=ft.icons.EXIT_TO_APP, bgcolor="#DC2626", color="#FFFFFF", on_click=checkout_room, expand=True),
        ], spacing=8),
        ft.Divider(),
        ft.Row([
            ft.ElevatedButton(tr(lang, "copy_rec"), icon=ft.icons.CONTENT_COPY, on_click=lambda e: copy_text("Record", rec_txt()), expand=True),
            ft.ElevatedButton(tr(lang, "gov_portal"), icon=ft.icons.OPEN_IN_BROWSER, on_click=lambda e: (page.set_clipboard(rec_txt()), page.launch_url(gov_url), notify("Copied & Opened")), expand=True),
            ft.ElevatedButton(tr(lang, "gov_wa"), icon=ft.icons.SEND, on_click=lambda e: (page.set_clipboard(rec_txt()), page.launch_url(build_whatsapp_url(wa_num, rec_txt())), notify("Copied & Opened")), expand=True),
        ], spacing=6)
    ])
