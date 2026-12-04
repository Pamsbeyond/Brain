import flet as ft
from datetime import datetime
from db import get_setting, can_use_demo, increment_demo_usage, get_demo_remaining, check_activation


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
    r = conn.execute("""SELECT room_type, status, guest_name, national_id, phone, address, job, religion,
        check_in_date, rate, paid, notes, room_label, floor_name FROM rooms WHERE room_no=?""", (room_no,)).fetchone()
    r_type, r_status, r_name, r_nid, r_phone, r_addr, r_job, r_rel, r_checkin, r_rate, r_paid, r_notes, r_label, r_floor = r

    disp_label = (r_label or "").strip() or f"غرفة {room_no}"
    disp_floor = (r_floor or "").strip() or "الدور الأول"
    prev_paid = float(r_paid or 0)
    init_rate = float(r_rate or 0)
    rem_amount = max(0.0, init_rate - prev_paid)

    label_tf = ft.TextField(label="اسم الغرفة / الشقة", value=disp_label, expand=True)
    floor_tf = ft.TextField(label="الدور / الطابق", value=disp_floor, expand=True)

    status_dd = ft.Dropdown(label="حالة الوحدة", value=r_status, options=[
        ft.dropdown.Option("vacant", "شاغرة"),
        ft.dropdown.Option("occupied", "مشغولة"),
        ft.dropdown.Option("cleaning", "تنظيف / صيانة"),
    ])
    name_tf = ft.TextField(label="اسم النزيل", value=r_name or "", expand=True)
    nid_tf = ft.TextField(label="الرقم القومي أو رقم الجواز", value=r_nid or "", expand=True)
    phone_tf = ft.TextField(label="رقم الهاتف", value=r_phone or "", keyboard_type=ft.KeyboardType.PHONE, expand=True)
    addr_tf = ft.TextField(label="العنوان / بلد القدوم", value=r_addr or "", expand=True)
    job_tf = ft.TextField(label="المهنة", value=r_job or "", expand=True)
    rel_tf = ft.TextField(label="الديانة / الجنسية", value=r_rel or "", expand=True)

    rem_label = ft.Text(
        f"المتبقي على الغرفة: {rem_amount} ج.م",
        color="#F59E0B" if rem_amount > 0 else "#22C55E",
        size=15, weight=ft.FontWeight.BOLD
    )

    def recalc_rem(e=None):
        try:
            rt = float(rate_tf.value or 0)
            pd = float(paid_tf.value or 0)
            rm = max(0.0, rt - pd)
            rem_label.value = f"المتبقي على الغرفة: {rm} ج.م"
            rem_label.color = "#F59E0B" if rm > 0 else "#22C55E"
            page.update()
        except ValueError:
            pass

    rate_tf = ft.TextField(label="إجمالي سعر الإقامة", value=str(init_rate), keyboard_type=ft.KeyboardType.NUMBER, on_change=recalc_rem, expand=True)
    paid_tf = ft.TextField(label="إجمالي المدفوع", value=str(prev_paid), keyboard_type=ft.KeyboardType.NUMBER, on_change=recalc_rem, expand=True)
    notes_tf = ft.TextField(label="ملاحظات الغرفة أو الصيانة", value=r_notes or "")
    send_to_cashier_cb = ft.Checkbox(label="إرسال الملاحظة لتنبيهات الكاشير والمدير", value=False)
    def on_ocr_front(e: ft.FilePickerResultEvent):
        if not e.files: return
        notify("جاري قراءة وجه البطاقة...")
        f_obj = next(iter(e.files))
        res = extract_id_from_image(f_obj.path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            nid_tf.value = res.get("nid") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            addr_tf.value = res.get("address") or addr_tf.value
            page.update()
            notify("تم استخراج بيانات الوجه")
        else:
            notify(f"تعذرت القراءة: {res.get('text', '')}")

    def on_ocr_back(e: ft.FilePickerResultEvent):
        if not e.files: return
        notify("جاري قراءة ظهر البطاقة...")
        f_obj = next(iter(e.files))
        res = extract_id_back_from_image(f_obj.path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            job_tf.value = res.get("job") or job_tf.value
            rel_tf.value = res.get("religion") or rel_tf.value
            page.update()
            notify("تم استخراج بيانات الظهر")
        else:
            notify(f"تعذرت القراءة: {res.get('text', '')}")

    def on_ocr_passport(e: ft.FilePickerResultEvent):
        if not e.files: return
        notify("جاري قراءة جواز السفر...")
        f_obj = next(iter(e.files))
        res = extract_passport_from_image(f_obj.path, get_setting(conn, "ocr_api_key", info.get("ocr_api_key", "helloworld")))
        if res.get("ok"):
            nid_tf.value = res.get("passport_no") or nid_tf.value
            name_tf.value = res.get("name") or name_tf.value
            rel_tf.value = res.get("nationality") or rel_tf.value
            page.update()
            notify("تم استخراج بيانات جواز السفر!")
        else:
            notify(f"تعذرت قراءة الجواز: {res.get('text', '')}")

    fp_front = ft.FilePicker(on_result=on_ocr_front)
    fp_back = ft.FilePicker(on_result=on_ocr_back)
    fp_pass = ft.FilePicker(on_result=on_ocr_passport)
    page.overlay.extend([fp_front, fp_back, fp_pass])
    def save_room(e):
                # التحقق من رصيد النسخة التجريبية عند تسكين نزيل (occupied)
        if status_dd.value == "occupied" and r_status != "occupied":
            if not can_use_demo(conn):
                notify("انتهت النسخة التجريبية (10 تسكين)! اضغط على الشريط العلوي لتفعيل النسخة الكاملة.")
                return

        try:
            rate_val = float(rate_tf.value or 0)
            total_paid = 0.0 if status_dd.value == "vacant" else float(paid_tf.value or 0)
        except ValueError:
            notify("أدخل أرقاماً صحيحة للمبالغ")
            return

        new_label = (label_tf.value or "").strip() or f"غرفة {room_no}"
        new_floor = (floor_tf.value or "").strip() or "الدور الأول"
        added_cash = max(0.0, total_paid - prev_paid)
        now_str = datetime.now().strftime("%Y-%m-%d %I:%M %p")
        checkin = "" if status_dd.value == "vacant" else (r_checkin or now_str)
        nid_clean = (nid_tf.value or "").strip()
        name_clean = (name_tf.value or "").strip()
        note_clean = (notes_tf.value or "").strip()

        conn.execute("""UPDATE rooms SET status=?, guest_name=?, national_id=?, phone=?, address=?, job=?, religion=?,
            check_in_date=?, rate=?, paid=?, notes=?, room_label=?, floor_name=? WHERE room_no=?""",
            (status_dd.value, name_clean, nid_clean, (phone_tf.value or "").strip(),
             (addr_tf.value or "").strip(), (job_tf.value or "").strip(), (rel_tf.value or "").strip(),
             checkin, rate_val, total_paid, note_clean, new_label, new_floor, room_no))

        if added_cash > 0:
            rem_after = max(0.0, rate_val - total_paid)
            rem_txt = f" (متبقي {rem_after})" if rem_after > 0 else " (خالص)"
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
                 parsed.get("governorate", "جواز/أخرى"), (addr_tf.value or "").strip(), (job_tf.value or "").strip(),
                 (rel_tf.value or "").strip(), (phone_tf.value or "").strip(), checkin, state.get("active_emp") or "",
                 "مسجل تلقائياً", datetime.now().strftime("%Y-%m-%d %H:%M")))
                if status_dd.value == "occupied" 
                   increment_demo_usage(conn)

        conn.commit()
        if not check_activation(conn):
            notify(f"تم الحفظ! متبقي {get_demo_remaining(conn)} حركات في النسخة التجريبية")
        else:
            notify("تم الحفظ بنجاح")
        show_home()


    def checkout_room(e):
        out_time = f"خروج: {datetime.now().strftime('%Y-%m-%d %I:%M %p')}"
        conn.execute("UPDATE rooms SET status='cleaning', guest_name='', national_id='', phone='', address='', job='', religion='', check_in_date='', paid=0, notes=? WHERE room_no=?", (out_time, room_no))
        conn.commit()
        notify("تم تسجيل المغادرة")
        show_home()

    gov_url = get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "https://digital.gov.eg"))
    wa_num = get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", ""))

    def rec_txt():
        parsed = parse_egyptian_id(nid_tf.value) or {}
        full_unit = f"{label_tf.value} - {floor_tf.value}"
        return format_gov_record(full_unit, name_tf.value, nid_tf.value, addr_tf.value, phone_tf.value,
            r_checkin or datetime.now().strftime("%Y-%m-%d %I:%M %p"), parsed.get("governorate", ""), parsed.get("birth_date", ""),
            parsed.get("gender", ""), job_tf.value, rel_tf.value)

    finance_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=8, border=ft.border.all(1, p.get("border")),
        content=ft.Column([ft.Row([rate_tf, paid_tf], spacing=8), rem_label], spacing=8)
    )

    render_screen([
        nav_header(f"{disp_label} | {disp_floor}", show_home),
        ft.Row([label_tf, floor_tf], spacing=8),
        ft.Row([
            ft.ElevatedButton("وجه بطاقة", icon=ft.icons.CAMERA_ALT, on_click=lambda e: fp_front.pick_files(allow_multiple=False), expand=True),
            ft.ElevatedButton("ظهر بطاقة", icon=ft.icons.FLIP_CAMERA_ANDROID, on_click=lambda e: fp_back.pick_files(allow_multiple=False), expand=True),
            ft.ElevatedButton("جواز سفر", icon=ft.icons.AIRPLANE_TICKET, on_click=lambda e: fp_pass.pick_files(allow_multiple=False), expand=True),
        ], spacing=6),
        status_dd,
        ft.Row([name_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text("الاسم", name_tf.value))]),
        ft.Row([nid_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text("الهوية/الجواز", nid_tf.value))]),
        ft.Row([phone_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text("الهاتف", phone_tf.value))]),
        ft.Row([addr_tf, ft.IconButton(ft.icons.COPY, on_click=lambda e: copy_text("العنوان", addr_tf.value))]),
        ft.Row([job_tf, rel_tf], spacing=8),
        finance_card,
        notes_tf,
        send_to_cashier_cb,
        ft.Row([
            ft.ElevatedButton("حفظ التعديلات", icon=ft.icons.SAVE, bgcolor="#16A34A", color="#FFFFFF", on_click=save_room, expand=True),
            ft.ElevatedButton("تسجيل مغادرة", icon=ft.icons.EXIT_TO_APP, bgcolor="#DC2626", color="#FFFFFF", on_click=checkout_room, expand=True),
        ], spacing=8),
        ft.Divider(),
        ft.Row([
            ft.ElevatedButton("نسخ السجل", icon=ft.icons.CONTENT_COPY, on_click=lambda e: copy_text("السجل الحكومي", rec_txt()), expand=True),
            ft.ElevatedButton("البوابة الحكومية", icon=ft.icons.OPEN_IN_BROWSER, on_click=lambda e: (page.set_clipboard(rec_txt()), page.launch_url(gov_url), notify("تم نسخ السجل وفتح البوابة")), expand=True),
            ft.ElevatedButton("واتساب الحكومة", icon=ft.icons.SEND, on_click=lambda e: (page.set_clipboard(rec_txt()), page.launch_url(build_whatsapp_url(wa_num, rec_txt())), notify("تم نسخ السجل وفتح واتساب")), expand=True),
        ], spacing=6)
    ])
