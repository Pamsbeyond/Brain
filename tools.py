import urllib.request
import urllib.parse
import json
import re
import base64
import ssl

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
    if len(nid) != 14:
        return None
    century = "19" if nid[0] == "2" else ("20" if nid[0] == "3" else None)
    if not century:
        return None
    year = f"{century}{nid[1:3]}"
    month = nid[3:5]
    day = nid[5:7]
    gov = GOV_CODES.get(nid[7:9], "غير محدد")
    gender = "ذكر" if int(nid[12]) % 2 == 1 else "أنثى"
    return {
        "nid": nid,
        "birth_date": f"{year}-{month}-{day}",
        "governorate": gov,
        "gender": gender
    }

def _call_ocr(image_path: str, api_key: str):
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode("utf-8")
    ext = image_path.split(".")[-1].lower()
    if ext == "jpg":
        ext = "jpeg"
    data = urllib.parse.urlencode({
        "apikey": api_key,
        "base64Image": f"data:image/{ext};base64,{img_b64}",
        "language": "ara",
        "isOverlayRequired": "false"
    }).encode("utf-8")
    req = urllib.request.Request("https://api.ocr.space/parse/image", data=data)
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    parsed = res.get("ParsedResults", [])
    if not parsed:
        return ""
    return parsed[0].get("ParsedText", "").strip()

def extract_id_from_image(image_path: str, api_key: str = "helloworld"):
    try:
        full_text = _call_ocr(image_path, api_key)
        if not full_text:
            return {"ok": False, "text": "", "nid": "", "name": "", "address": ""}
        trans = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
        clean_text = full_text.translate(trans)
        match = re.search(r"\d{14}", clean_text.replace(" ", ""))
        nid = match.group(0) if match else ""

        ignore_words = ["جمهورية", "مصر", "العربية", "بطاقة", "تحقيق", "الشخصية", "الرقم", "القومي", "تاريخ"]
        lines = [l.strip() for l in full_text.splitlines() if len(l.strip()) > 3]
        arabic_lines = [
            l for l in lines
            if re.search(r"[\u0600-\u06FF]", l) and not any(w in l for w in ignore_words)
        ]

        extracted_name = ""
        extracted_address = ""
        if len(arabic_lines) >= 2:
            extracted_name = f"{arabic_lines[0]} {arabic_lines[1]}".strip()
        elif len(arabic_lines) == 1:
            extracted_name = arabic_lines[0]

        if len(arabic_lines) >= 3:
            extracted_address = " - ".join(arabic_lines[2:4]).strip()

        return {
            "ok": True,
            "text": full_text,
            "nid": nid,
            "name": extracted_name,
            "address": extracted_address
        }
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
        job_lines = [
            l for l in lines
            if re.search(r"[\u0600-\u06FF]", l) and not any(w in l for w in ignore_words)
        ]
        job = job_lines[0] if job_lines else ""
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
        return f"https://wa.me/{clean_phone}?text={encoded_msg}"
    return f"https://wa.me/?text={encoded_msg}"

def build_autofill_js(guest_data: dict):
    payload = json.dumps(guest_data, ensure_ascii=False)
    return f"""
    (function() {{
        const data = {payload};
        const map = [
            {{ keys: ['name', 'fullname', 'guest', 'اسم', 'النزيل'], val: data.name }},
            {{ keys: ['nid', 'national', 'ssn', 'id_no', 'identity', 'قومي', 'بطاقة', 'هوية'], val: data.nid }},
            {{ keys: ['address', 'addr', 'street', 'عنوان', 'محل'], val: data.address }},
            {{ keys: ['phone', 'mobile', 'tel', 'هاتف', 'محمول', 'موبايل'], val: data.phone }},
            {{ keys: ['job', 'profession', 'work', 'occupation', 'مهنة', 'وظيفة'], val: data.job }},
            {{ keys: ['religion', 'ديانة'], val: data.religion }},
            {{ keys: ['room', 'غرفة'], val: String(data.room_no || '') }},
            {{ keys: ['birth', 'dob', 'ميلاد'], val: data.birth_date }},
            {{ keys: ['gov', 'city', 'محافظة'], val: data.governorate }},
            {{ keys: ['checkin', 'arrival', 'دخول'], val: data.check_in }}
        ];

        let filled = 0;
        const inputs = document.querySelectorAll('input, textarea, select');
        inputs.forEach(el => {{
            if (el.type === 'hidden' || el.disabled || el.readOnly) return;
            const hint = ((el.name || '') + ' ' + (el.id || '') + ' ' + (el.placeholder || '') + ' ' + (el.getAttribute('aria-label') || '')).toLowerCase();
            let labelText = '';
            if (el.id) {{
                const lbl = document.querySelector(`label[for="${{el.id}}"]`);
                if (lbl) labelText = lbl.innerText.toLowerCase();
            }}
            const combined = hint + ' ' + labelText;
            for (const item of map) {{
                if (!item.val) continue;
                if (item.keys.some(k => combined.includes(k))) {{
                    el.focus();
                    el.value = item.val;
                    el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    filled++;
                    break;
                }}
            }}
        }});
        return filled;
    }})();
    """
