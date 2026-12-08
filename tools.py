import urllib.request, urllib.parse, json, re, ssl, os, io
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
    "RUS": "Russia / روسيا", "UKR": "Ukraine / أوكرانيا", "TUR": "Turkey / تركيا",
    "IND": "India / الهند", "PAK": "Pakistan / باكستان", "CHN": "China / الصين"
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

def _compress_image(image_path: str) -> bytes:
    try:
        from PIL import Image
        with Image.open(image_path) as img:
            img = img.convert("RGB")
            img.thumbnail((1000, 1000))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=70)
            return buf.getvalue()
    except Exception:
        file_size = os.path.getsize(image_path)
        if file_size > 1500000:
            raise RuntimeError("حجم الصورة كبير جداً على ذاكرة الهاتف (أكبر من 1.5 ميجا). التقط صورة بدقة أقل أو قص الحواف.")
        with open(image_path, "rb") as f:
            return f.read()

def _call_ocr(image_path: str, api_key: str, lang: str = "ara"):
    img_bytes = _compress_image(image_path)
    boundary = "----HotelBoundary987654321"
    key_to_use = (api_key or "").strip() or "K8559113771752988957"
    fields = {"apikey": key_to_use, "language": lang, "OCREngine": "2", "scale": "true"}
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"scan.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode("utf-8"))
    body.extend(img_bytes)
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        "https://api." + "ocr.space/parse/image",
        data=bytes(body),
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": "Mozilla/5.0"}
    )
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=45, context=ctx) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    if res.get("IsErroredOnProcessing"):
        err = res.get("ErrorMessage") or ["OCR Error"]
        raise RuntimeError(err[0] if isinstance(err, list) else str(err))
    parsed = res.get("ParsedResults") or []
    return (parsed[0].get("ParsedText", "") if parsed else "").strip()

def extract_id_from_image(image_path: str, api_key: str = "K8559113771752988957"):
    try:
        full_text = _call_ocr(image_path, api_key, "ara")
        if not full_text:
            return {"ok": False, "text": "لم يتم قراءة نص، تأكد من وضوح الصورة"}
        clean = full_text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
        match = re.search(r"\d{14}", re.sub(r"\s+", "", clean))
        nid = match.group(0) if match else ""
        ignore = ["جمهورية", "مصر", "العربية", "بطاقة", "تحقيق", "الشخصية", "الرقم", "القومي", "تاريخ"]
        lines = [l.strip() for l in full_text.splitlines() if len(l.strip()) > 3]
        ar = [l for l in lines if re.search(r"[\u0600-\u06FF]", l) and not any(w in l for w in ignore)]
        name = f"{ar[0]} {ar[1]}".strip() if len(ar) >= 2 else (ar[0] if ar else "")
        addr = " - ".join(ar[2:4]).strip() if len(ar) >= 3 else ""
        return {"ok": True, "text": full_text, "nid": nid, "name": name, "address": addr}
    except Exception as e:
        return {"ok": False, "text": str(e)}

def extract_id_back_from_image(image_path: str, api_key: str = "K8559113771752988957"):
    try:
        full_text = _call_ocr(image_path, api_key, "ara")
        if not full_text:
            return {"ok": False, "text": "الصورة غير واضحة"}
        religion = next((r for r in ["مسلم", "مسلمة", "مسيحي", "مسيحية"] if r in full_text), "")
        ignore = ["بطاقة", "سارية", "حتى", "تاريخ", "النوع", "الديانة", "الحالة", "الاجتماعية", "أعزب", "آنسة", "متزوج", "متزوجة", "ذكر", "أنثى", "مسلم", "مسلمة", "مسيحي", "مسيحية"]
        lines = [l.strip() for l in full_text.splitlines() if len(l.strip()) > 3]
        jobs = [l for l in lines if re.search(r"[\u0600-\u06FF]", l) and not any(w in l for w in ignore)]
        return {"ok": True, "job": jobs[0] if jobs else "", "religion": religion}
    except Exception as e:
        return {"ok": False, "text": str(e)}

def extract_passport_from_image(image_path: str, api_key: str = "K8559113771752988957"):
    try:
        full_text = _call_ocr(image_path, api_key, "eng")
        lines = [re.sub(r"\s+", "", l.upper()) for l in full_text.splitlines() if "<" in l and len(l.strip()) >= 24]
        p_no, full_name, nat = "", "", ""
        for idx, l in enumerate(lines):
            if l.startswith(("P<", "V<")):
                nat = l[2:5].replace("<", "")
                np = l[5:].split("<<")
                full_name = f"{np[1].replace('<', ' ').strip() if len(np)>1 else ''} {np[0].replace('<', ' ').strip()}".strip()
            elif l.startswith(("I<", "ID", "AC")) and len(l) >= 28:
                nat = l[2:5].replace("<", "")
                p_no = l[5:14].replace("<", "").strip()
                if idx + 2 < len(lines) and "<<" in lines[idx + 2]:
                    np = lines[idx + 2].split("<<")
                    full_name = f"{np[1].replace('<', ' ').strip() if len(np)>1 else ''} {np[0].replace('<', ' ').strip()}".strip()
            elif len(l) >= 28 and not l.startswith(("P<", "I<", "V<")):
                if not p_no: p_no = l[:9].replace("<", "").strip()
                if not nat and len(l) >= 13: nat = l[10:13].replace("<", "")
        if not p_no and not full_name:
            return {"ok": False, "text": "تأكد من وضوح سطور الرموز أسفل الجواز"}
        return {"ok": True, "passport_no": p_no, "name": full_name, "nationality": COUNTRY_CODES.get(nat, nat)}
    except Exception as e:
        return {"ok": False, "text": str(e)}

def format_gov_record(room_label, guest_name, nid, address, phone, check_in, gov_name="", birth_date="", gender="", job="", religion=""):
    return f"الوحدة: {room_label} | الاسم: {guest_name} | الهوية/الجواز: {nid} | الميلاد: {birth_date} | النوع: {gender} | الجنسية/الديانة: {religion or '-'} | المهنة: {job or '-'} | المحافظة/البلد: {gov_name} | العنوان: {address or '-'} | الهاتف: {phone or '-'} | الدخول: {check_in}"

def build_whatsapp_url(phone_number: str, message_text: str):
    clean = re.sub(r"\D", "", str(phone_number or ""))
    if clean.startswith("01") and len(clean) == 11:
        clean = "2" + clean
    enc = urllib.parse.quote(message_text)
    return f"whatsapp://send?phone={clean}&text={enc}" if clean else f"whatsapp://send?text={enc}"

def generate_shift_pdf(out_path: str, hotel_name: str, logo_path: str, emp_name: str, inc: float, exp: float, net: float, txs: list, unpaid_rooms: list, notes: list, logs: list):
    lines = [
        f"SHIFT REPORT - {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"Income: {inc:,.0f} | Expenses: {exp:,.0f} | Net Cash: {net:,.0f}",
        "--------------------------------------------------",
        "OCCUPIED & UNPAID ROOMS:"
    ]
    for item in unpaid_rooms:
        if len(item) >= 6:
            r_no, g_n, rt, srv, pd, rm = item
            lines.append(f"Room {r_no}: Rate={rt:,.0f} + Srv={srv:,.0f} | Paid={pd:,.0f} | Rem={rm:,.0f}")
    lines.append("--------------------------------------------------")
    lines.append("CASHIER TRANSACTIONS:")
    for t_emp, t_kind, t_amt, t_note in txs[:25]:
        sign = "+" if t_kind == "income" else "-"
        lines.append(f"{sign} {t_amt:,.0f} ({t_kind})")

    y = 780
    stream_cmds = ["BT", "/F1 11 Tf"]
    for line in lines:
        safe = line.encode("ascii", "ignore").decode("ascii").replace("(", "[").replace(")", "]")
        stream_cmds.append(f"1 0 0 1 40 {y} Tm ({safe}) Tj")
        y -= 16
        if y < 50: break
    stream_cmds.append("ET")
    stream = "\n".join(stream_cmds).encode("ascii")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(pdf))
        pdf.extend(o)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode("ascii"))
    with open(out_path, "wb") as f:
        f.write(pdf)
    return out_path

