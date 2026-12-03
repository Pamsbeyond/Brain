import urllib.request, urllib.parse, json, re, base64, ssl, io, os
from datetime import datetime

GOV_CODES = {
    "01": "القاهرة", "02": "الإسكندرية", "03": "بورسعيد", "04": "السويس",
    "11": "دمياط", "12": "الدقهلية", "13": "الشرقية", "14": "القليوبية",
    "15": "كفر الشيخ", "16": "الغربية", "17": "المنوفية", "18": "البحيرة",
    "19": "الإسماعيلية", "21": "الجيزة", "22": "بني سويف", "23": "الفيوم",
    "24": "المنيا", "25": "أسيوط", "26": "سوهاج", "27": "قنا",
    "28": "أسوان", "29": "الأقصر", "31": "البحر الأحمر", "32": "الوادي الجديد",
    "33": "مطروح", "34": "شمال سيناء", "35": "جنوب سيناء", "88": "خارج الجمهورية"
}

def parse_egyptian_id(nid: str):
    nid = re.sub(r"\D", "", str(nid))
    if len(nid) != 14: return None
    century = "19" if nid.startswith("2") else ("20" if nid.startswith("3") else None)
    if not century: return None
    return {
        "nid": nid,
        "birth_date": f"{century}{nid[1:3]}-{nid[3:5]}-{nid[5:7]}",
        "governorate": GOV_CODES.get(nid[7:9], "غير محدد"),
        "gender": "ذكر" if int(nid[12:13]) % 2 == 1 else "أنثى"
    }

def _call_ocr(image_path: str, api_key: str, lang: str = "auto"):
    try:
        from PIL import Image
        img = Image.open(image_path).convert("RGB")
        img.thumbnail((1000, 1000))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=70, optimize=True)
        img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception:
        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode("utf-8")

    data = urllib.parse.urlencode({
        "apikey": api_key,
        "base64Image": f"data:image/jpeg;base64,{img_b64}",
        "language": lang,
        "OCREngine": "2",
        "isOverlayRequired": "false"
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://ocr.space",
        data=data,
        headers={"apikey": api_key, "User-Agent": "Mozilla/5.0"}
    )
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=35, context=ctx) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    if res.get("IsErroredOnProcessing"):
        err_msg = res.get("ErrorMessage") or ["خطأ في المعالجة"]
        raise RuntimeError(err_msg[0] if isinstance(err_msg, list) else str(err_msg))
    parsed = res.get("ParsedResults") or []
    first = next(iter(parsed), {})
    return first.get("ParsedText", "").strip()

def extract_id_from_image(image_path: str, api_key: str = "helloworld"):
    try:
        full_text = _call_ocr(image_path, api_key, "auto")
        if not full_text:
            return {"ok": False, "text": "لم يتم التعرف على نص", "nid": "", "name": "", "address": ""}
        trans = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
        clean_text = full_text.translate(trans)
        match = re.search(r"\d{14}", re.sub(r"\s+", "", clean_text))
        nid = match.group(0) if match else ""

        ignore_words = ["جمهورية", "مصر", "العربية", "بطاقة", "تحقيق", "الشخصية", "الرقم", "القومي", "تاريخ"]
        lines = [l.strip() for l in full_text.splitlines() if len(l.strip()) > 3]
        arabic_lines = [l for l in lines if re.search(r"[\u0600-\u06FF]", l) and not any(w in l for w in ignore_words)]

        it = iter(arabic_lines)
        l1, l2, l3, l4 = next(it, ""), next(it, ""), next(it, ""), next(it, "")
        extracted_name = f"{l1} {l2}".strip()
        extracted_address = " - ".join([x for x in (l3, l4) if x]).strip()

        return {"ok": True, "text": full_text, "nid": nid, "name": extracted_name, "address": extracted_address}
    except Exception as e:
        return {"ok": False, "text": str(e), "nid": "", "name": "", "address": ""}

def extract_id_back_from_image(image_path: str, api_key: str = "helloworld"):
    try:
        full_text = _call_ocr(image_path, api_key, "auto")
        if not full_text:
            return {"ok": False, "text": "فارغ", "job": "", "religion": ""}
        religion = ""
        for rel in ["مسلم", "مسلمة", "مسيحي", "مسيحية"]:
            if rel in full_text:
                religion = rel
                break
        ignore_words = ["بطاقة", "سارية", "حتى", "تاريخ", "النوع", "الديانة", "الحالة", "الاجتماعية", "أعزب", "آنسة", "متزوج", "متزوجة", "ذكر", "أنثى", "مسلم", "مسلمة", "مسيحي", "مسيحية"]
        lines = [l.strip() for l in full_text.splitlines() if len(l.strip()) > 3]
        job_lines = [l for l in lines if re.search(r"[\u0600-\u06FF]", l) and not any(w in l for w in ignore_words)]
        job = next(iter(job_lines), "")
        return {"ok": True, "job": job, "religion": religion}
    except Exception as e:
        return {"ok": False, "text": str(e), "job": "", "religion": ""}

def extract_passport_from_image(image_path: str, api_key: str = "helloworld"):
    try:
        full_text = _call_ocr(image_path, api_key, "eng")
        if not full_text:
            return {"ok": False, "text": "لم يتم قراءة الجواز"}
        lines = [re.sub(r"\s+", "", l.upper()) for l in full_text.splitlines() if "<" in l and len(l.strip()) >= 25]
        passport_no, full_name, nationality = "", "", ""
        for l in lines:
            if l.startswith("P<"):
                nationality = l[2:5].replace("<", "")
                name_part = l[5:].split("<<")
                surname = name_part[0].replace("<", " ").strip()
                given = name_part[1].replace("<", " ").strip() if len(name_part) > 1 else ""
                full_name = f"{given} {surname}".strip()
            elif len(l) >= 28 and not l.startswith("P<"):
                passport_no = l[:9].replace("<", "").strip()
                if not nationality and len(l) >= 13:
                    nationality = l[10:13].replace("<", "")
        if not passport_no and not full_name:
            return {"ok": False, "text": "تأكد من وضوح السطرين أسفل الجواز"}
        return {"ok": True, "passport_no": passport_no, "name": full_name, "nationality": nationality}
    except Exception as e:
        return {"ok": False, "text": str(e)}

def format_gov_record(room_label, guest_name, nid, address, phone, check_in, gov_name="", birth_date="", gender="", job="", religion=""):
    return (
        f"الوحدة: {room_label} | الاسم: {guest_name} | الهوية/الجواز: {nid} | "
        f"الميلاد: {birth_date} | النوع: {gender} | الديانة/الجنسية: {religion or '-'} | "
        f"المهنة: {job or '-'} | المحافظة: {gov_name} | العنوان: {address or '-'} | "
        f"الهاتف: {phone or '-'} | الدخول: {check_in}"
    )

def build_whatsapp_url(phone_number: str, message_text: str):
    clean_phone = re.sub(r"\D", "", str(phone_number or ""))
    if clean_phone.startswith("01") and len(clean_phone) == 11:
        clean_phone = "2" + clean_phone
    encoded_msg = urllib.parse.quote(message_text)
    if clean_phone:
        return f"whatsapp://send?phone={clean_phone}&text={encoded_msg}"
    return f"whatsapp://send?text={encoded_msg}"

def _ar(text: str) -> str:
    s = str(text or "")
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(s))
    except Exception:
        return s

def generate_shift_pdf(out_path: str, hotel_name: str, logo_path: str, emp_name: str, inc: float, exp: float, net: float, txs: list, unpaid_rooms: list, notes: list, logs: list):
    from fpdf import FPDF
    pdf = FPDF()
    pdf.add_page()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    font_path = os.path.join(base_dir, "assets", "arabic.ttf")
    has_ar_font = os.path.exists(font_path)
    if has_ar_font:
        pdf.add_font("Cairo", "", font_path)
        pdf.set_font("Cairo", size=14)
    else:
        pdf.set_font("Helvetica", size=12)

    if logo_path and os.path.exists(logo_path):
        try:
            pdf.image(logo_path, x=170, y=10, w=25)
        except Exception:
            pass

    f_name = "Cairo" if has_ar_font else "Helvetica"
    pdf.cell(0, 10, _ar(f"تقرير وردية وكاشير - {hotel_name}"), new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font(f_name, size=10)
    pdf.cell(0, 8, _ar(f"الموظف المسؤول: {emp_name} | التاريخ: {datetime.now().strftime('%Y-%m-%d %I:%M %p')}"), new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(6)

    pdf.set_fill_color(230, 240, 255)
    pdf.cell(0, 9, _ar(f"إجمالي التحصيل: {inc} ج.م   |   المصروفات: {exp} ج.م   |   صافي الصندوق: {net} ج.م"), new_x="LMARGIN", new_y="NEXT", align="C", fill=True)
    pdf.ln(5)

    if unpaid_rooms:
        pdf.set_font(f_name, size=11)
        pdf.cell(0, 8, _ar("--- مستحقات متبقية على الغرف ---"), new_x="LMARGIN", new_y="NEXT", align="R")
        pdf.set_font(f_name, size=9)
        for r_lbl, g_name, rem in unpaid_rooms:
            pdf.cell(0, 7, _ar(f"• {r_lbl} ({g_name}): متبقي {rem} ج.م"), new_x="LMARGIN", new_y="NEXT", align="R")
        pdf.ln(4)

    if notes:
        pdf.set_font(f_name, size=11)
        pdf.cell(0, 8, _ar("--- ملاحظات الصيانة والإدارة ---"), new_x="LMARGIN", new_y="NEXT", align="R")
        pdf.set_font(f_name, size=9)
        for n_room, n_txt, n_emp in notes:
            prefix = f"[{n_room}] " if n_room else ""
            pdf.cell(0, 7, _ar(f"• {prefix}{n_txt} (بواسطة: {n_emp})"), new_x="LMARGIN", new_y="NEXT", align="R")
        pdf.ln(4)

    if txs:
        pdf.set_font(f_name, size=11)
        pdf.cell(0, 8, _ar("--- حركات الكاشير الأخيرة ---"), new_x="LMARGIN", new_y="NEXT", align="R")
        pdf.set_font(f_name, size=9)
        for t_emp, t_kind, t_amt, t_note in txs[:20]:
            sign = "تحصيل (+)" if t_kind == "income" else "مصروف (-)"
            pdf.cell(0, 7, _ar(f"• {sign} {t_amt} ج.م | {t_note} ({t_emp})"), new_x="LMARGIN", new_y="NEXT", align="R")
        pdf.ln(4)

    if logs:
        pdf.set_font(f_name, size=11)
        pdf.cell(0, 8, _ar("--- سجل النزلاء الجدد ---"), new_x="LMARGIN", new_y="NEXT", align="R")
        pdf.set_font(f_name, size=9)
        for r_no, g_name, nid, c_in in logs[:15]:
            pdf.cell(0, 7, _ar(f"• وحدة {r_no} | {g_name} | هوية: {nid} | {c_in}"), new_x="LMARGIN", new_y="NEXT", align="R")

    pdf.output(out_path)

