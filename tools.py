import urllib.request, urllib.parse, json, re, ssl, os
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

COUNTRY_CODES = {
    "EGY": "Egypt / مصر", "SAU": "Saudi Arabia / السعودية", "ARE": "UAE / الإمارات",
    "KWT": "Kuwait / الكويت", "QAT": "Qatar / قطر", "BHR": "Bahrain / البحرين",
    "OMN": "Oman / عمان", "JOR": "Jordan / الأردن", "LBN": "Lebanon / لبنان",
    "SYR": "Syria / سوريا", "IRQ": "Iraq / العراق", "YEM": "Yemen / اليمن",
    "PSE": "Palestine / فلسطين", "SDN": "Sudan / السودان", "LBY": "Libya / ليبيا",
    "TUN": "Tunisia / تونس", "DZA": "Algeria / الجزائر", "MAR": "Morocco / المغرب",
    "USA": "USA / أمريكا", "GBR": "UK / بريطانيا", "DEU": "Germany / ألمانيا",
    "FRA": "France / فرنسا", "ITA": "Italy / إيطاليا", "ESP": "Spain / إسبانيا",
    "RUS": "Russia / روسيا", "UKR": "Ukraine / أوكرانيا", "POL": "Poland / بولندا",
    "TUR": "Turkey / تركيا", "IND": "India / الهند", "PAK": "Pakistan / باكستان",
    "CHN": "China / الصين", "JPN": "Japan / اليابان", "KOR": "South Korea / كوريا",
    "CAN": "Canada / كندا", "AUS": "Australia / أستراليا", "BRA": "Brazil / البرازيل"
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
    with open(image_path, "rb") as f:
        img_bytes = f.read()

    boundary = "----HotelAppBoundary7MA4YWxkTrZu0gW"
    fields = {
        "apikey": api_key,
        "language": lang,
        "OCREngine": "2",
        "scale": "true",
        "isOverlayRequired": "false"
    }
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"id.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode("utf-8"))
    body.extend(img_bytes)
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        "https://ocr.space",
        data=bytes(body),
        method="POST",
        headers={
            "apikey": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "Mozilla/5.0 (Linux; Android 13)"
        }
    )
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=45, context=ctx) as resp:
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
    """قراءة عالمية لجوازات السفر والهويات الذكية (MRZ TD3 & TD1) لكل بلدان العالم"""
    try:
        full_text = _call_ocr(image_path, api_key, "eng")
        if not full_text:
            return {"ok": False, "text": "No text detected / لم يتم قراءة المستند"}
        lines = [re.sub(r"\s+", "", l.upper()) for l in full_text.splitlines() if "<" in l and len(l.strip()) >= 24]
        passport_no, full_name, nat_code, birth_date, gender = "", "", "", "", ""

        for idx, l in enumerate(lines):
            # تنسيق جوازات السفر العالمية (TD3 - 44 حرف)
            if l.startswith(("P<", "V<")):
                nat_code = l[2:5].replace("<", "")
                name_part = l[5:].split("<<")
                surname = name_part[0].replace("<", " ").strip()
                given = name_part[1].replace("<", " ").strip() if len(name_part) > 1 else ""
                full_name = f"{given} {surname}".strip()
            # تنسيق بطاقات الهوية الوطنية الدولية (TD1 - 30 حرف)
            elif l.startswith(("I<", "ID", "AC")) and len(l) >= 28:
                nat_code = l[2:5].replace("<", "")
                passport_no = l[5:14].replace("<", "").strip()
                if idx + 1 < len(lines) and len(lines[idx + 1]) >= 18:
                    l2 = lines[idx + 1]
                    if not nat_code:
                        nat_code = l2[15:18].replace("<", "")
                    g_char = l2[7:8]
                    gender = "ذكر / M" if g_char == "M" else ("أنثى / F" if g_char == "F" else "")
                if idx + 2 < len(lines) and "<<" in lines[idx + 2]:
                    np = lines[idx + 2].split("<<")
                    full_name = f"{np[1].replace('<', ' ').strip() if len(np)>1 else ''} {np[0].replace('<', ' ').strip()}".strip()
            # السطر الثاني في جواز السفر العالمي
            elif len(l) >= 28 and not l.startswith(("P<", "I<", "V<")):
                if not passport_no:
                    passport_no = l[:9].replace("<", "").strip()
                if not nat_code and len(l) >= 13:
                    nat_code = l[10:13].replace("<", "")
                if len(l) >= 21:
                    g_char = l[20:21]
                    gender = "ذكر / M" if g_char == "M" else ("أنثى / F" if g_char == "F" else "")
                    b_raw = re.sub(r"\D", "", l[13:19])
                    if len(b_raw) == 6:
                        yy = int(b_raw[:2])
                        cent = "20" if yy <= 26 else "19"
                        birth_date = f"{cent}{b_raw[:2]}-{b_raw[2:4]}-{b_raw[4:6]}"

        if not passport_no and not full_name:
            return {"ok": False, "text": "Ensure bottom MRZ lines are clear / تأكد من وضوح سطور الرموز أسفل الجواز"}

        nat_display = COUNTRY_CODES.get(nat_code, nat_code)
        return {
            "ok": True,
            "passport_no": passport_no,
            "name": full_name,
            "nationality": nat_display,
            "birth_date": birth_date,
            "gender": gender
        }
    except Exception as e:
        return {"ok": False, "text": str(e)}

def format_gov_record(room_label, guest_name, nid, address, phone, check_in, gov_name="", birth_date="", gender="", job="", religion=""):
    return (
        f"الوحدة: {room_label} | الاسم: {guest_name} | الهوية/الجواز: {nid} | "
        f"الميلاد: {birth_date} | النوع: {gender} | الجنسية/الديانة: {religion or '-'} | "
        f"المهنة: {job or '-'} | المحافظة/البلد: {gov_name} | العنوان: {address or '-'} | "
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

def generate_shift_pdf(out_path: str, hotel_name: str, logo_path: str, emp_name: str, inc: float, exp: float, net: float, txs: list, unpaid_rooms: list, notes: list, logs: list):
    html_path = out_path.replace(".pdf", ".html")
    unpaid_html = "".join([f"<li><b>{r_lbl}</b> ({g_name}): متبقي <span style='color:#d97706'>{rem}</span></li>" for r_lbl, g_name, rem in unpaid_rooms]) or "<li>لا توجد مستحقات متبقية</li>"
    notes_html = "".join([f"<li><b>[{n_room}]</b> {n_txt} <i>({n_emp})</i></li>" if n_room else f"<li>{n_txt} <i>({n_emp})</i></li>" for n_room, n_txt, n_emp in notes]) or "<li>لا توجد ملاحظات</li>"
    txs_html = "".join([f"<tr><td>{t_emp}</td><td>{'تحصيل +' if t_kind=='income' else 'مصروف -'}</td><td>{t_amt}</td><td>{t_note}</td></tr>" for t_emp, t_kind, t_amt, t_note in txs[:25]])
    logs_html = "".join([f"<tr><td>{r_no}</td><td>{g_name}</td><td>{nid}</td><td>{c_in}</td></tr>" for r_no, g_name, nid, c_in in logs[:20]])

    html = f"""<!DOCTYPE html>
<html dir="rtl" lang="ar">
<head><meta charset="utf-8"><title>تقرير وردية - {hotel_name}</title>
<style>
body{{font-family:Tahoma,Arial,sans-serif;padding:20px;background:#f8fafc;color:#0f172a}}
.box{{background:#fff;padding:16px;border-radius:10px;border:1px solid #cbd5e1;margin-bottom:14px}}
h2,h3{{margin:0 0 10px 0;color:#1e3a8a}}
.summary{{display:flex;justify-content:space-around;background:#eff6ff;padding:12px;border-radius:8px;font-weight:bold}}
table{{width:100%;border-collapse:collapse;margin-top:8px;font-size:13px}}
th,td{{border:1px solid #cbd5e1;padding:6px;text-align:right}}
th{{background:#e2e8f0}}
</style></head>
<body>
<div class="box">
  <h2>تقرير وردية وكاشير - {hotel_name}</h2>
  <p>الموظف المسؤول: <b>{emp_name}</b> | التاريخ: {datetime.now().strftime('%Y-%m-%d %I:%M %p')}</p>
  <div class="summary">
    <span style="color:#16a34a">التحصيل: {inc}</span>
    <span style="color:#dc2626">المصروفات: {exp}</span>
    <span style="color:#2563eb">صافي الصندوق: {net}</span>
  </div>
</div>
<div class="box"><h3>مستحقات متبقية على الغرف</h3><ul>{unpaid_html}</ul></div>
<div class="box"><h3>ملاحظات الصيانة والإدارة</h3><ul>{notes_html}</ul></div>
<div class="box"><h3>حركات الكاشير الأخيرة</h3><table><tr><th>الموظف</th><th>النوع</th><th>المبلغ</th><th>البيان</th></tr>{txs_html}</table></div>
<div class="box"><h3>سجل النزلاء الجدد</h3><table><tr><th>الوحدة</th><th>الاسم</th><th>الهوية/الجواز</th><th>الدخول</th></tr>{logs_html}</table></div>
</body></html>"""

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    return html_path
