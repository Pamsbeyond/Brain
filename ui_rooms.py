import flet as ft
from datetime import datetime
from db import get_setting, add_room_charge, get_room_charges, get_room_charges_total, delete_room_charge, clear_room_charges
from tools import parse_egyptian_id, extract_id_from_image, extract_id_back_from_image, extract_passport_from_image, format_gov_record, build_whatsapp_url
from lang import tr

def open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no):
    lang = state.get("lang", "ar")
    curr = get_setting(conn, "currency_en" if lang == "en" else "currency_ar", "EGP" if lang == "en" else "ج.م")

    r = conn.execute("SELECT room_type, status, guest_name, national_id, phone, address, job, religion, check_in_date, rate, paid, notes, room_label, floor_name FROM rooms WHERE room_no=?", (room_no,)).fetchone()
    r_type, r_status, r_name, r_nid, r_phone, r_addr, r_job, r_rel, r_checkin, r_rate, r_paid, r_notes, r_label, r_floor = r

    disp_label = (r_label or "").strip() or f"{tr(lang, 'room_prefix')} {room_no}"
    disp_floor = (r_floor or "").strip() or tr(lang, "floor_default")
    prev_paid = float(r_paid or 0)
    init_rate = float(r_rate or 0)
    extra_total = get_room_charges_total(conn, room_no)
    grand_total = init_rate + extra_total
    rem_amount = max(0.0, grand_total - prev_paid)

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

    summary_lbl = ft.Text(f"الإقامة: {init_rate:,.0f} + الخدمات: {extra_total:,.0f} = الإجمالي: {grand_total:,.0f} {curr}", size=13, color=p.get("sub"))
    rem_label = ft.Text(f"المتبقي على الغرفة: {rem_amount:,.0f} {curr}", color="#F59E0B" if rem_amount > 0 else "#22C55E", size=17, weight=ft.FontWeight.BOLD)

    def recalc_rem(e=None):
        try:
            rt = float(rate_tf.value or 0)
            pd = float(paid_tf.value or 0)
            ext = get_room_charges_total(conn, room_no)
            gt = rt + ext
            rm = max(0.0, gt - pd)
            summary_lbl.value = f"الإقامة: {rt:,.0f} + الخدمات: {ext:,.0f} = الإجمالي: {gt:,.0f} {curr}"
            rem_label.value = f"المتبقي على الغرفة: {rm:,.0f} {curr}"
            rem_label.color = "#F59E0B" if rm > 0 else "#22C55E"
            page.update()
        except ValueError:
            pass
    rate_tf = ft.TextField(label=tr(lang, "rate_lbl"), value=f"{init_rate:g}", keyboard_type=ft.KeyboardType.NUMBER, on_change=recalc_rem, expand=True)
    paid_tf = ft.TextField(label=tr(lang, "paid_lbl"), value=f"{prev_paid:g}", keyboard_type=ft.KeyboardType.NUMBER, on_change=recalc_rem, expand=True)
    notes_tf = ft.TextField(label=tr(lang, "notes_lbl"), value=r_notes or "")
    send_to_cashier_cb = ft.Checkbox(label=tr(lang, "send_cashier_cb"), value=False)

    def quick_save_draft():
        try: rt = float(rate_tf.value or 0)
        except ValueError: rt = init_rate
        try: pd = float(paid_tf.value or 0)
        except ValueError: pd = prev_paid
        st_val = "occupied" if (name_tf.value or "").strip() and status_dd.value == "vacant" else status_dd.value
        chk = r_checkin or datetime.now().strftime("%Y-%m-%d %I:%M %p")
        conn.execute("UPDATE rooms SET status=?, guest_name=?, national_id=?, phone=?, address=?, job=?, religion=?, check_in_date=?, rate=?, paid=?, notes=?, room_label=?, floor_name=? WHERE room_no=?",
            (st_val, (name_tf.value or "").strip(), (nid_tf.value or "").strip(), (phone_tf.value or "").strip(), (addr_tf.value or "").strip(), (job_tf.value or "").strip(), (rel_tf.value or "").strip(), chk, rt, pd, (notes_tf.value or "").strip(), (label_tf.value or "").strip() or disp_label, (floor_tf.value or "").strip() or disp_floor, room_no))
        conn.commit()

    srv_cat_dd = ft.Dropdown(value="drinks", options=[
        ft.dropdown.Option("drinks", tr(lang, "cat_drinks")),
        ft.dropdown.Option("spa", tr(lang, "cat_spa")),
        ft.dropdown.Option("facilities", tr(lang, "cat_facilities")),
    ])
    srv_item_tf = ft.TextField(label=tr(lang, "srv_name"), expand=True)
    srv_price_tf = ft.TextField(label=tr(lang, "srv_price"), keyboard_type=ft.KeyboardType.NUMBER, width=100)

    def handle_add_service(e):
        item_n = (srv_item_tf.value or "").strip()
        try: pr = float(srv_price_tf.value or 0)
        except ValueError: pr = 0.0
        if not item_n or pr <= 0: return notify("أدخل اسم الخدمة والسعر")
        quick_save_draft()
        add_room_charge(conn, room_no, srv_cat_dd.value, item_n, pr, state.get("active_emp") or "", datetime.now().strftime("%Y-%m-%d %H:%M"))
        notify(f"تمت إضافة {item_n} ({pr:,.0f} {curr})")
        open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no)

    def handle_del_service(cid):
        quick_save_draft()
        delete_room_charge(conn, cid)
        open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no)

    charges_widgets = [
        ft.Row([
            ft.Text(f"• {c[2]}: {c[3]:,.0f} {curr}", size=12, color=p.get("text"), expand=True),
            ft.IconButton(ft.icons.DELETE_OUTLINE, icon_color="#EF4444", icon_size=18, on_click=lambda e, cid=c[0]: handle_del_service(cid))
        ], spacing=4) for c in get_room_charges(conn, room_no)
    ]

    services_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, p.get("border")),
        content=ft.Column([
            ft.Text(tr(lang, "services_title"), weight=ft.FontWeight.BOLD, color=p.get("accent"), size=14),
            srv_cat_dd,
            ft.Row([srv_item_tf, srv_price_tf], spacing=6),
            ft.ElevatedButton(tr(lang, "add_srv_btn"), icon=ft.icons.ADD_SHOPPING_CART, on_click=handle_add_service, width=400),
            *charges_widgets,
            ft.Text(f"{tr(lang, 'srv_total')} {extra_total:,.0f} {curr}", weight=ft.FontWeight.BOLD, color="#38BDF8", size=13)
        ], spacing=6)
    )
    
    def _safe_file_path(e: ft.FilePickerResultEvent):
        if not e.files:
            return None
        f = e.files[0]
        p_str = getattr(f, "path", None)
        if not p_str or str(p_str).startswith("content://"):
            notify("⚠️ هاتفك يمنع الوصول المباشر للمسار؛ اختر الصورة من مجلد الصور (DCIM/Pictures) وليس (الأخيرة/Recent)")
            return None
        return p_str

    def on_ocr_front(e: ft.FilePickerResultEvent):
        fpath = _safe_file_path(e)
        if not fpath: return
        notify("جاري قراءة وجه البطاقة...")
        res = extract_id_from_image(fpath, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "")))
        if res.get("ok"):
            nid_tf.value = res.get("nid") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            addr_tf.value = res.get("address") or addr_tf.value
            if status_dd.value == "vacant": status_dd.value = "occupied"
            quick_save_draft()
            page.update()
            notify("تم استخراج بيانات الوجه وحفظها!")
        else: notify(f"خطأ: {res.get('text', '')}")

    def on_ocr_back(e: ft.FilePickerResultEvent):
        fpath = _safe_file_path(e)
        if not fpath: return
        notify("جاري قراءة ظهر البطاقة...")
        res = extract_id_back_from_image(fpath, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "")))
        if res.get("ok"):
            job_tf.value = res.get("job") or job_tf.value
            rel_tf.value = res.get("religion") or rel_tf.value
            quick_save_draft()
            page.update()
            notify("تم استخراج بيانات الظهر وحفظها!")
        else: notify(f"خطأ: {res.get('text', '')}")

    def on_ocr_passport(e: ft.FilePickerResultEvent):
        fpath = _safe_file_path(e)
        if not fpath: return
        notify("جاري قراءة الجواز الدولي...")
        res = extract_passport_from_image(fpath, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "")))
        if res.get("ok"):
            nid_tf.value = res.get("passport_no") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            rel_tf.value = res.get("nationality") or rel_tf.value
            if res.get("nationality") and not addr_tf.value: addr_tf.value = res.get("nationality")
            if status_dd.value == "vacant": status_dd.value = "occupied"
            quick_save_draft()
            page.update()
            notify("تم استخراج بيانات الجواز وحفظها!")
        else: notify(f"خطأ: {res.get('text', '')}")

    def open_gov_portal(e):
        quick_save_draft()
        nid_clean = (nid_tf.value or "").strip()
        parsed = parse_egyptian_id(nid_clean) or {}
        rec = format_gov_record(
            label_tf.value or disp_label, name_tf.value or "-", nid_clean or "-",
            addr_tf.value or "-", phone_tf.value or "-", r_checkin or datetime.now().strftime("%Y-%m-%d %I:%M %p"),
            parsed.get("governorate", ""), parsed.get("birth_date", ""), parsed.get("gender", ""),
            job_tf.value or "-", rel_tf.value or "-"
        )
        page.set_clipboard(rec)
        gov_url = get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "https://digital.gov.eg")).strip()
        if not gov_url.startswith("http"):
            gov_url = "https://" + gov_url
        page.launch_url(gov_url)
        notify("تم نسخ بيانات النزيل وفتح الموقع الحكومي!")
    def send_gov_whatsapp(e):
        quick_save_draft()
        nid_clean = (nid_tf.value or "").strip()
        parsed = parse_egyptian_id(nid_clean) or {}
        rec = format_gov_record(
            label_tf.value or disp_label, name_tf.value or "-", nid_clean or "-",
            addr_tf.value or "-", phone_tf.value or "-", r_checkin or datetime.now().strftime("%Y-%m-%d %I:%M %p"),
            parsed.get("governorate", ""), parsed.get("birth_date", ""), parsed.get("gender", ""),
            job_tf.value or "-", rel_tf.value or "-"
        )
        page.set_clipboard(rec)
        gov_wa = get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", ""))
        page.launch_url(build_whatsapp_url(gov_wa, rec))
        notify("تم نسخ السجل الحكومي وفتح واتساب!")

    def send_guest_invoice_wa(e):
        quick_save_draft()
        try:
            rt = float(rate_tf.value or 0)
            pd = float(paid_tf.value or 0)
        except ValueError:
            rt, pd = init_rate, prev_paid
        charges_list = get_room_charges(conn, room_no)
        ext = sum(c[3] for c in charges_list)
        tot = rt + ext
        rm = max(0.0, tot - pd)
        h_name = get_setting(conn, "hotel_name", info.get("hotel_name", "الفندق"))
        srv_lines = "\n".join([f"   - {c[2]}: {c[3]:,.0f} {curr}" for c in charges_list]) or "   - لا يوجد"
        msg = (
            f"🏨 *{h_name} - فاتورة تفصيلية*\n"
            f"━━━━━━━━━━━━━━\n"
            f"• الوحدة: *{label_tf.value or disp_label}* ({floor_tf.value or disp_floor})\n"
            f"• النزيل: *{name_tf.value or '-'}*\n"
            f"• الهوية/الجواز: *{nid_tf.value or '-'}*\n"
            f"• الهاتف: *{phone_tf.value or '-'}*\n"
            f"• العنوان: *{addr_tf.value or '-'}*\n"
            f"• المهنة: *{job_tf.value or '-'}*\n"
            f"━━━━━━━━━━━━━━\n"
            f"• الإقامة: *{rt:,.0f} {curr}*\n"
            f"• الخدمات الإضافية:\n{srv_lines}\n"
            f"• إجمالي الخدمات: *{ext:,.0f} {curr}*\n"
            f"━━━━━━━━━━━━━━\n"
            f"💰 الإجمالي الكلي: *{tot:,.0f} {curr}*\n"
            f"✅ المدفوع: *{pd:,.0f} {curr}*\n"
            f"⚠️ *المتبقي:* *{rm:,.0f} {curr}*"
        )
        page.set_clipboard(msg)
        page.launch_url(build_whatsapp_url(phone_tf.value or "", msg))
        notify("تم نسخ الفاتورة التفصيلية وفتح واتساب!")


    def do_checkout(e):
        new_label = (label_tf.value or "").strip() or f"{tr(lang, 'room_prefix')} {room_no}"
        new_floor = (floor_tf.value or "").strip() or tr(lang, "floor_default")
        clear_room_charges(conn, room_no)
        conn.execute("UPDATE rooms SET status='vacant', guest_name='', national_id='', phone='', address='', job='', religion='', check_in_date='', rate=0, paid=0, notes='', room_label=?, floor_name=? WHERE room_no=?",
            (new_label, new_floor, room_no))
        conn.commit()
        notify("✅ تمت مغادرة النزيل وتصفير الحسابات بنجاح!")
        show_home()

    def save_room(e):
        try:
            rate_val = float(rate_tf.value or 0)
            total_paid = 0.0 if status_dd.value == "vacant" else float(paid_tf.value or 0)
        except ValueError: return notify("أدخل أرقاماً صحيحة")

        new_label = (label_tf.value or "").strip() or f"{tr(lang, 'room_prefix')} {room_no}"
        new_floor = (floor_tf.value or "").strip() or tr(lang, "floor_default")
        now_str = datetime.now().strftime("%Y-%m-%d %I:%M %p")
        checkin = "" if status_dd.value == "vacant" else (r_checkin or now_str)
        nid_clean, name_clean, note_clean = (nid_tf.value or "").strip(), (name_tf.value or "").strip(), (notes_tf.value or "").strip()
        ext_now = get_room_charges_total(conn, room_no)

        if status_dd.value == "vacant":
            do_checkout(e)
            return

        last_ho = conn.execute("SELECT created_at FROM handovers ORDER BY id DESC LIMIT 1").fetchone()
        since = last_ho[0] if last_ho else "2000-01-01 00:00"
        shift_paid = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND room_no=? AND created_at > ?", (room_no, since)).fetchone()[0]
        cash_diff = total_paid - float(shift_paid or 0)

        conn.execute("UPDATE rooms SET status=?, guest_name=?, national_id=?, phone=?, address=?, job=?, religion=?, check_in_date=?, rate=?, paid=?, notes=?, room_label=?, floor_name=? WHERE room_no=?",
            (status_dd.value, name_clean, nid_clean, (phone_tf.value or "").strip(), (addr_tf.value or "").strip(), (job_tf.value or "").strip(), (rel_tf.value or "").strip(), checkin, rate_val, total_paid, note_clean, new_label, new_floor, room_no))

        if abs(cash_diff) > 0:
            rem_after = max(0.0, (rate_val + ext_now) - total_paid)
            rem_txt = f" (متبقي {rem_after:,.0f})" if rem_after > 0 else " (خالص)"
            if cash_diff > 0:
                conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                    (state.get("active_emp"), "income", cash_diff, room_no, f"{new_label} - {name_clean}{rem_txt}", datetime.now().strftime("%Y-%m-%d %H:%M")))
            else:
                conn.execute("DELETE FROM transactions WHERE kind='income' AND room_no=? AND created_at > ?", (room_no, since))
                if total_paid > 0:
                    conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                        (state.get("active_emp"), "income", total_paid, room_no, f"{new_label} - {name_clean}{rem_txt}", datetime.now().strftime("%Y-%m-%d %H:%M")))

        if send_to_cashier_cb.value and note_clean:
            conn.execute("INSERT INTO shift_notes (emp_name, room_label, note_text, created_at) VALUES (?,?,?,?)",
                (state.get("active_emp") or "", new_label, note_clean, datetime.now().strftime("%Y-%m-%d %H:%M")))

        if status_dd.value == "occupied" and name_clean:
            parsed = parse_egyptian_id(nid_clean) or {}
            conn.execute("INSERT INTO gov_logs (room_no, guest_name, national_id, birth_date, gender, governorate, address, job, religion, phone, check_in_date, emp_name, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (room_no, name_clean, nid_clean, parsed.get("birth_date", ""), parsed.get("gender", ""), parsed.get("governorate", ""), (addr_tf.value or "").strip(), (job_tf.value or "").strip(), (rel_tf.value or "").strip(), (phone_tf.value or "").strip(), checkin, state.get("active_emp"), datetime.now().strftime("%Y-%m-%d %H:%M")))

        conn.commit()
        notify("تم حفظ بيانات الغرفة وتحديث الكاشير!")
        show_home()

    def copy_row(tf, lbl):
        return ft.Row([ft.IconButton(ft.icons.CONTENT_COPY, icon_color=p.get("accent"), on_click=lambda e: copy_text(lbl, tf.value)), tf], spacing=4)

    render_screen([
        nav_header(f"{disp_label} | {disp_floor}", show_home),
        ft.Container(padding=10, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, "#F59E0B" if rem_amount > 0 else "#22C55E"),
            content=ft.Column([rem_label, summary_lbl], spacing=2)),
        ft.Row([label_tf, floor_tf], spacing=8),
        ft.Row([
            ft.ElevatedButton("وجه بطاقة", icon=ft.icons.CAMERA_ALT, on_click=lambda e: fp_front.pick_files(allow_multiple=False, file_type=ft.FilePickerFileType.IMAGE), expand=True),
            ft.ElevatedButton("ظهر بطاقة", icon=ft.icons.FLIP_CAMERA_ANDROID, on_click=lambda e: fp_back.pick_files(allow_multiple=False, file_type=ft.FilePickerFileType.IMAGE), expand=True),
            ft.ElevatedButton("جواز / دولي", icon=ft.icons.PUBLIC, on_click=lambda e: fp_pass.pick_files(allow_multiple=False, file_type=ft.FilePickerFileType.IMAGE), expand=True),
        ], spacing=6),
        status_dd, copy_row(name_tf, "الاسم"), copy_row(nid_tf, "الرقم القومي/الجواز"), copy_row(phone_tf, "الهاتف"), copy_row(addr_tf, "العنوان"),
        ft.Row([job_tf, rel_tf], spacing=8),
        services_card,
        ft.Container(padding=12, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, p.get("accent")),
            content=ft.Column([
                ft.Text("💰 الحسابات والدفع", weight=ft.FontWeight.BOLD, color=p.get("accent"), size=14),
                ft.Row([rate_tf, paid_tf], spacing=8), summary_lbl, rem_label,
            ], spacing=6)),
        notes_tf, send_to_cashier_cb,
        ft.ElevatedButton("🌐 الرفع على الموقع الحكومي (نسخ وفتح)", icon=ft.icons.LANGUAGE, bgcolor="#7C3AED", color="#FFFFFF", on_click=open_gov_portal, width=400, height=44),
        ft.Row([
            ft.ElevatedButton("ترحيل السجل واتساب", icon=ft.icons.SHARE, bgcolor="#0284C7", color="#FFFFFF", on_click=send_gov_whatsapp, expand=True),
            ft.ElevatedButton("فاتورة النزيل واتساب", icon=ft.icons.RECEIPT_LONG, bgcolor="#16A34A", color="#FFFFFF", on_click=send_guest_invoice_wa, expand=True),
        ], spacing=8),
        ft.ElevatedButton("حفظ البيانات / Save", icon=ft.icons.SAVE, bgcolor="#22C55E", color="#FFFFFF", on_click=save_room, width=400, height=48),
        ft.ElevatedButton("🚪 مغادرة النزيل وتصفير الحساب (Check-Out)", icon=ft.icons.EXIT_TO_APP, bgcolor="#DC2626", color="#FFFFFF", on_click=do_checkout, width=400, height=46)
    ])
