import urllib.request, urllib.parse, json, re, base64, ssl, io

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

def _call_ocr(image_path: str, api_key: str):
    try:
        from PIL import Image
        img = Image.open(image_path).convert("RGB")
        img.thumbnail((1200, 1200))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=68, optimize=True)
        img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        mime = "jpeg"
    except Exception:
        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode("utf-8")
        mime = "jpeg"

    data = urllib.parse.urlencode({
        "apikey": api_key,
        "base64Image": f"data:image/{mime};base64,{img_b64}",
        "language": "ara",
        "OCREngine": "2",
        "isOverlayRequired": "false"
    }).encode("utf-8")
    req = urllib.request.Request("https://ocr.space", data=data)
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    parsed = res.get("ParsedResults") or []
    first = next(iter(parsed), {})
    return first.get("ParsedText", "").strip()

def extract_id_from_image(image_path: str, api_key: str = "helloworld"):
    try:
        full_text = _call_ocr(image_path, api_key)
        if not full_text:
            return {"ok": False, "text": "", "nid": "", "name": "", "address": ""}
        trans = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
        clean_text = full_text.translate(trans)
        match = re.search(r"\d{14}", re.sub(r"\s+", "", clean_text))
        nid = match.group(0) if match else ""

        ignore_words = ["جمهورية", "مصر", "العربية", "بطاقة", "تحقيق", "الشخصية", "الرقم", "القومي", "تاريخ"]
        lines = [l.strip() for l in full_text.splitlines() if len(l.strip()) > 3]
        arabic_lines = [l for l in lines if re.search(r"[\u0600-\u06FF]", l) and not any(w in l for w in ignore_words)]

        it = iter(arabic_lines)
        l1 = next(it, "")
        l2 = next(it, "")
        l3 = next(it, "")
        l4 = next(it, "")
        extracted_name = f"{l1} {l2}".strip()
        extracted_address = " - ".join([x for x in (l3, l4) if x]).strip()

        return {"ok": True, "text": full_text, "nid": nid, "name": extracted_name, "address": extracted_address}
    except Exception as e:
        return {"ok": False, "text": str(e), "nid": "", "name": "", "address": ""}

def extract_id_back_from_image(image_path: str, api_key: str = "helloworld"):
    try:
        full_text = _call_ocr(image_path, api_key)
        if not full_text:
            return {"ok": False, "job": "", "religion": ""}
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
    except Exception:
        return {"ok": False, "job": "", "religion": ""}

def format_gov_record(room_no, guest_name, nid, address, phone, check_in, gov_name="", birth_date="", gender="", job="", religion=""):
    return (
        f"غرفة: {room_no} | الاسم: {guest_name} | الرقم القومي: {nid} | "
        f"الميلاد: {birth_date} | النوع: {gender} | الديانة: {religion or '-'} | "
        f"المهنة: {job or '-'} | المحافظة: {gov_name} | العنوان: {address or '-'} | "
        f"الهاتف: {phone or '-'} | الدخول: {check_in}"
    )

def build_whatsapp_url(phone_number: str, message_text: str):
    clean_phone = re.sub(r"\D", "", str(phone_number or ""))
    if clean_phone.startswith("01") and len(clean_phone) == 11:
        clean_phone = "2" + clean_phone
    encoded_msg = urllib.parse.quote(message_text)
    if clean_phone:
        return f"https://wa.me{clean_phone}?text={encoded_msg}"
    return f"https://wa.me?text={encoded_msg}"
