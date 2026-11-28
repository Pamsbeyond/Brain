import flet as ft
from datetime import datetime, date
from db import get_setting

try:
    from tools import parse_egyptian_id, extract_id_from_image, extract_id_back_from_image, format_gov_record, build_whatsapp_url
except Exception:
    parse_egyptian_id = lambda x: {}
    extract_id_from_image = lambda p, k="": {"ok": False}
    extract_id_back_from_image = lambda p, k="": {"ok": False}
    format_gov_record = lambda *a: ""
    build_whatsapp_url = lambda p, m: "https://wa.me"

def open_room_screen(page, conn, info, state, p, notify, copy_text, render_screen, nav_header, show_home, room_no):
    r = conn.execute("SELECT room_type, status, guest_name, national_id, phone, address, job, religion, check_in_date, rate, paid, notes FROM rooms WHERE room_no=?", (room_no,)).fetchone()
    r_type, r_status, r_name, r_nid, r_phone, r_addr, r_job, r_rel, r_checkin, r_rate, r_paid, r_notes = r

    status_dd = ft.Dropdown(label="حالة الغرفة", value=r_status, options=[
        ft.dropdown.Option("vacant", "شاغرة"),
        ft.dropdown.Option("occupied", "مشغولة"),
        ft.dropdown.Option("cleaning", "تنظيف / صيانة"),
    ])
    name_tf = ft.TextField(label="اسم النزيل", value=r_name or "", expand=True)
    nid_tf = ft.TextField(label="الرقم القومي (14 رقم)", value=r_nid or "", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    phone_tf = ft.TextField(label="رقم الهاتف", value=r_phone or "", keyboard_type=ft.KeyboardType.PHONE, expand=True)
    addr_tf = ft.TextField(label="العنوان", value=r_addr or "", expand=True)
    job_tf = ft.TextField(label="المهنة", value=r_job or "", expand=True)
    rel_tf = ft.TextField(label="الديانة", value=r_rel or "", expand=True)
    rate_tf = ft.TextField(label="سعر الإقامة", value=str(r_rate or 0), keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    paid_tf = ft.TextField(label="المدفوع الآن", value="0", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    notes_tf = ft.TextField(label="ملاحظات", value=r_notes or "")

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
            notify("تعذرت القراءة")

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
            notify("تعذرت القراءة")

    fp_front = ft.FilePicker(on_result=on_ocr_front)
    fp_back = ft.FilePicker(on_result=on_ocr_back)
    page.overlay.extend([fp_front, fp_back])

    def save_room(e):
        try:
            rate_val, new_paid = float(rate_tf.value or 0), float(paid_tf.value or 0)
        except ValueError:
            notify("أدخل أرقاماً صحيحة للمبالغ")
            return
        total_paid = 0 if status_dd.value == "vacant" else (r_paid or 0) + new_paid
        checkin = "" if status_dd.value == "vacant" else (r_checkin or date.today().isoformat())
        nid_clean = (nid_tf.value or "").strip()
        name_clean = (name_tf.value or "").strip()

        conn.execute("""UPDATE rooms SET status=?, guest_name=?, national_id=?, phone=?, address=?, job=?, religion=?,
            check_in_date=?, rate=?, paid=?, notes=? WHERE room_no=?""",
            (status_dd.value, name_clean, nid_clean, (phone_tf.value or "").strip(),
             (addr_tf.value or "").strip(), (job_tf.value or "").strip(), (rel_tf.value or "").strip(),
             checkin, rate_val, total_paid, (notes_tf.value or "").strip(), room_no))

        if new_paid > 0:
            conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
                (state.get("active_emp"), "income", new_paid, room_no, f"غرفة {room_no} - {name_clean}", datetime.now().strftime("%Y-%m-%d %H:%M")))

        if status_dd.value == "occupied" and len(nid_clean) == 14:
            parsed = parse_egyptian_id(nid_clean) or {}
            conn.execute("""INSERT INTO gov_logs (room_no, guest_name, national_id, birth_date, gender, governorate,
                address, job, religion, phone, check_in_date, emp_name, synced_status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (room_no, name_clean, nid_clean, parsed.get("birth_date", ""), parsed.get("gender", ""),
                 parsed.get("governorate", ""), (addr_tf.value or "").strip(), (job_tf.value or "").strip(),
                 (rel_tf.value or "").strip(), (phone_tf.value or "").strip(), checkin, state.get("active_emp") or "",
                 "مسجل تلقائياً", datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        notify("تم الحفظ بنجاح")
        show_home()

    def checkout_room(e):
        conn.execute("UPDATE rooms SET status='cleaning', guest_name='', national_id='', phone='', address='', job='', religion='', check_in_date='', paid=0, notes='' WHERE room_no=?", (room_no,))
        conn.commit()
        notify("تم تسجيل المغادرة")
        show_home()

    gov_url = get_setting(conn, "gov_portal_url", info.get("gov_portal_url", "https://digital.gov.eg"))
    wa_num = get_setting(conn, "gov_whatsapp_number", info.get("gov_whatsapp_number", ""))

    def rec_txt():
        parsed = parse_egyptian_id(nid_tf.value) or {}
        return format_gov_record(room_no, name_tf.value, nid_tf.value, addr_tf.value, phone_tf.value,
            r_checkin or date.today().isoformat(), parsed.get("governorate", ""), parsed.get("birth_date", ""),
            parsed.get("gender", ""), job_tf.value, rel_tf.value)

    render_screen([
        nav_header(f"غرفة {room_no} ({'دائم' if r_type=='permanent' else 'يومي'})", show_home),
        ft.Row([
            ft.ElevatedButton("وجه البطاقة", icon=ft.Icons.CAMERA_ALT, on_click=lambda e: fp_front.pick_files(allow_multiple=False), expand=True),
            ft.ElevatedButton("ظهر البطاقة", icon=ft.Icons.FLIP_CAMERA_ANDROID, on_click=lambda e: fp_back.pick_files(allow_multiple=False), expand=True),
        ], spacing=8),
        status_dd,
        ft.Row([name_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("الاسم", name_tf.value))]),
        ft.Row([nid_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("الرقم القومي", nid_tf.value))]),
        ft.Row([phone_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("الهاتف", phone_tf.value))]),
        ft.Row([addr_tf, ft.IconButton(ft.Icons.COPY, on_click=lambda e: copy_text("العنوان", addr_tf.value))]),
        ft.Row([job_tf, rel_tf]),
        ft.Text(f"المدفوع سابقاً: {r_paid or 0} ج.م", color=p.get("accent"), weight=ft.FontWeight.BOLD),
        ft.Row([rate_tf, paid_tf]),
        notes_tf,
        ft.Row([
            ft.ElevatedButton("نسخ السجل", icon=ft.Icons.CONTENT_COPY, on_click=lambda e: copy_text("السجل", rec_txt()), expand=True),
            ft.ElevatedButton("واتساب", icon=ft.Icons.SEND, on_click=lambda e: page.launch_url(build_whatsapp_url(wa_num, rec_txt())), expand=True),
        ], spacing=8),
        ft.ElevatedButton("البوابة الحكومية", icon=ft.Icons.OPEN_IN_BROWSER, on_click=lambda e: page.launch_url(gov_url), width=400),
        ft.Row([
            ft.ElevatedButton("حفظ", icon=ft.Icons.SAVE, bgcolor="#16A34A", color="#FFFFFF", on_click=save_room, expand=True),
            ft.ElevatedButton("مغادرة", icon=ft.Icons.EXIT_TO_APP, bgcolor="#DC2626", color="#FFFFFF", on_click=checkout_room, expand=True),
        ], spacing=8)
    ])
