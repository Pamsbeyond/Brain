import os
import flet as ft
from datetime import datetime, timedelta
from db import get_setting, get_storage_dir, get_logo_path, get_room_charges_total
from tools import generate_shift_pdf, build_whatsapp_url
from lang import tr

def open_cashier_screen(page, conn, info, state, p, curr, notify, render_screen, nav_header, show_home):
    lang = state.get("lang", "ar")
    last_ho = conn.execute("SELECT created_at FROM handovers ORDER BY id DESC LIMIT 1").fetchone()
    since = last_ho[0] if last_ho else "2000-01-01 00:00"
    inc = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at > ?", (since,)).fetchone()[0]
    exp = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at > ?", (since,)).fetchone()[0]
    net = inc - exp

    d7 = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    d30 = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    inc_7d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at >= ?", (d7,)).fetchone()[0]
    exp_7d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at >= ?", (d7,)).fetchone()[0]
    inc_30d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income' AND created_at >= ?", (d30,)).fetchone()[0]
    exp_30d = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense' AND created_at >= ?", (d30,)).fetchone()[0]

    def send_rep(lbl, p_inc, p_exp):
        h_name = get_setting(conn, "hotel_name", info.get("hotel_name", "الفندق"))
        mgr = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
        msg = f"📊 *{lbl} - {h_name}*\n• التحصيل: *{p_inc:,.0f} {curr}*\n• المصروفات: *{p_exp:,.0f} {curr}*\n✅ *صافي الربح:* *{(p_inc - p_exp):,.0f} {curr}*"
        page.set_clipboard(msg)
        page.launch_url(build_whatsapp_url(mgr, msg))
        notify("تم نسخ التقرير المالي وفتح واتساب!")

    period_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("border")),
        content=ft.Column([
            ft.Text("📅 الملخص المالي (أسبوعي / شهري)", weight=ft.FontWeight.BOLD, color=p.get("accent"), size=13),
            ft.Row([
                ft.Text(f"7 أيام: +{inc_7d:,.0f} | -{exp_7d:,.0f} = {(inc_7d - exp_7d):,.0f} {curr}", size=12, color=p.get("text"), expand=True),
                ft.IconButton(ft.icons.SEND, icon_color="#22C55E", icon_size=18, on_click=lambda e: send_rep("تقرير آخر 7 أيام", inc_7d, exp_7d))
            ]),
            ft.Row([
                ft.Text(f"30 يوم: +{inc_30d:,.0f} | -{exp_30d:,.0f} = {(inc_30d - exp_30d):,.0f} {curr}", size=12, color=p.get("text"), expand=True),
                ft.IconButton(ft.icons.SEND, icon_color="#38BDF8", icon_size=18, on_click=lambda e: send_rep("تقرير آخر 30 يوم", inc_30d, exp_30d))
            ])
        ], spacing=4)
    )
    all_r = conn.execute("SELECT room_no, status, rate, room_type FROM rooms").fetchall()
    tot_r = max(1, len(all_r))
    occ_r = [r for r in all_r if r[1] == "occupied"]
    occ_cnt = len(occ_r)
    occ_pct = (occ_cnt / tot_r) * 100.0
    occ_rev = sum(float(r[2] or 0) + get_room_charges_total(conn, r[0]) for r in occ_r)
    adr_val = (occ_rev / occ_cnt) if occ_cnt > 0 else 0.0
    revpar_val = occ_rev / tot_r

    occ_rows = conn.execute("SELECT room_no, room_label, floor_name, guest_name, rate, paid FROM rooms WHERE status='occupied' ORDER BY room_no").fetchall()
    detailed_rooms = []
    unpaid_list = []
    for r_no, r_lbl, r_flr, g_name, r_rate, r_paid in occ_rows:
        ext_c = get_room_charges_total(conn, r_no)
        rt = float(r_rate or 0)
        pd = float(r_paid or 0)
        rem = max(0.0, (rt + ext_c) - pd)
        lbl = f"{(r_lbl or f'غرفة {r_no}')} ({r_flr or ''})".strip()
        detailed_rooms.append((r_no, g_name or "نزيل", rt, ext_c, pd, rem, lbl))
        if rem > 0:
            unpaid_list.append((lbl, g_name or "نزيل", rem))

    exp_amt = ft.TextField(label="قيمة المصروف", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    exp_note = ft.TextField(label="بيان المصروف", expand=True)
    note_room_tf = ft.TextField(label="الغرفة/الدور", expand=True)
    note_body_tf = ft.TextField(label="ملاحظة صيانة أو إدارة", expand=True)

    def refresh(): open_cashier_screen(page, conn, info, state, p, curr, notify, render_screen, nav_header, show_home)

    def add_exp(e):
        try: val = float(exp_amt.value or 0)
        except ValueError: return notify("أدخل مبلغاً صحيحاً")
        if val <= 0: return
        conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
            (state.get("active_emp"), "expense", val, 0, (exp_note.value or "").strip() or "مصروف عام", datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        notify("تم تسجيل المصروف")
        refresh()

    def add_shift_note(e):
        txt = (note_body_tf.value or "").strip()
        if not txt: return notify("اكتب الملاحظة أولاً")
        conn.execute("INSERT INTO shift_notes (emp_name, room_label, note_text, created_at) VALUES (?,?,?,?)",
            (state.get("active_emp") or "", (note_room_tf.value or "").strip(), txt, datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        notify("تمت إضافة الملاحظة")
        refresh()

    def resolve_note(nid):
        conn.execute("UPDATE shift_notes SET is_resolved=1 WHERE id=?", (nid,))
        conn.commit()
        refresh()
    def build_pdf_and_send(is_handover=False):
        hotel_name = get_setting(conn, "hotel_name", info.get("hotel_name", "الفندق"))
        mgr_wa = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
        txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 25").fetchall()
        active_notes = conn.execute("SELECT room_label, note_text, emp_name FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
        recent_logs = conn.execute("SELECT room_no, guest_name, national_id, check_in_date FROM gov_logs ORDER BY id DESC LIMIT 15").fetchall()

        shift_exps = conn.execute("SELECT note, amount FROM transactions WHERE kind='expense' AND created_at > ?", (since,)).fetchall()
        exp_details = "\n".join([f"• {e[0]}: {e[1]:,.0f} {curr}" for e in shift_exps]) if shift_exps else "• لا توجد مصروفات"

        rooms_lines = []
        for r_no, g_n, rt, ext_c, pd, rm, lbl in detailed_rooms:
            rooms_lines.append(
                f"• *{lbl}* | النزيل: {g_n}\n"
                f"  الإقامة: {rt:,.0f} | خدمات: {ext_c:,.0f} | المدفوع: {pd:,.0f} | *المتبقي: {rm:,.0f} {curr}*"
            )
        rooms_txt = "\n".join(rooms_lines) if rooms_lines else "• لا توجد غرف مشغولة"

        total_unpaid = sum(u[2] for u in unpaid_list)
        notes_details = "\n".join([f"• {n[0] + ': ' if n[0] else ''}{n[1]}" for n in active_notes]) if active_notes else "• لا توجد ملاحظات"

        occ_perm = sum(1 for r in all_r if r[1] == "occupied" and r[3] == "permanent")
        occ_daily = sum(1 for r in all_r if r[1] == "occupied" and r[3] != "permanent")
        vac_cnt = sum(1 for r in all_r if r[1] == "vacant")
        cln_cnt = sum(1 for r in all_r if r[1] == "cleaning")

        pdf_name = f"shift_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        pdf_path = os.path.join(get_storage_dir(), pdf_name)
        pdf_items = [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in detailed_rooms]
        try:
            generate_shift_pdf(pdf_path, hotel_name, get_logo_path(conn), state.get("active_emp") or "", inc, exp, net, txs, pdf_items, active_notes, recent_logs)
        except Exception as ex:
            notify(f"تنبيه PDF: {ex}")

        if is_handover:
            conn.execute("INSERT INTO handovers (from_emp, cash_amount, note, created_at) VALUES (?,?,?,?)",
                (state.get("active_emp"), net, f"تسليم وردية {net}", datetime.now().strftime("%Y-%m-%d %H:%M")))
            conn.commit()

        now_str = datetime.now().strftime("%Y-%m-%d | %I:%M %p")
        title_lbl = "تقرير تسليم الوردية الشامل" if is_handover else "تقرير متابعة الوردية الشامل"
        summary_msg = (
            f"📊 *{title_lbl}*\n🏨 *المنشأة:* {hotel_name}\n👤 *الموظف:* {state.get('active_emp')} | 📅 {now_str}\n"
            f"📈 *المؤشرات:* إشغال *{occ_pct:.1f}%* | ADR *{adr_val:,.0f}* | RevPAR *{revpar_val:,.0f}*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n💰 *الملخص المالي (الكاشير):*\n"
            f"• إجمالي التحصيل: *{inc:,.0f} {curr}*\n• إجمالي المصروفات: *{exp:,.0f} {curr}*\n✅ *صافي الصندوق:* *{net:,.0f} {curr}*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n🏨 *تفاصيل الغرف والحسابات:*\n{rooms_txt}\n📌 *إجمالي المتبقي:* *{total_unpaid:,.0f} {curr}*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n🧾 *تفاصيل المصاريف:*\n{exp_details}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n📝 *الملاحظات:*\n{notes_details}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n🛏️ *الغرف:* مشغولة *{occ_perm + occ_daily}* ({occ_perm} دائم + {occ_daily} يومي) | شاغرة *{vac_cnt}* | تنظيف *{cln_cnt}*\n"
            f"📄 *ملف PDF محفوظ بالتنزيلات:* {pdf_name}"
        )
        page.set_clipboard(summary_msg)
        page.launch_url(build_whatsapp_url(mgr_wa, summary_msg))
        import urllib.parse
        html_rep = f"""<!DOCTYPE html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><title>{title_lbl}</title><style>body{{font-family:sans-serif;padding:20px;line-height:1.6}}pre{{white-space:pre-wrap;font-family:inherit;font-size:15px}}</style></head><body onload="window.print()"><h2>{hotel_name} - {title_lbl}</h2><pre>{summary_msg}</pre></body></html>"""
        page.launch_url("data:text/html;charset=utf-8," + urllib.parse.quote(html_rep))

        notify(f"تم حفظ {pdf_name} وفتح واتساب!")
        if is_handover: show_home()
    kpi_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("accent")),
        content=ft.Column([
            ft.Text(tr(lang, "kpi_title"), weight=ft.FontWeight.BOLD, color=p.get("accent"), size=14),
            ft.Row([
                ft.Column([ft.Text(tr(lang, "occ_rate"), size=11, color=p.get("sub")), ft.Text(f"{occ_pct:.1f}%", size=16, weight=ft.FontWeight.BOLD, color="#22C55E")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                ft.Column([ft.Text("ADR", size=11, color=p.get("sub")), ft.Text(f"{adr_val:,.0f}", size=16, weight=ft.FontWeight.BOLD, color="#38BDF8")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                ft.Column([ft.Text("RevPAR", size=11, color=p.get("sub")), ft.Text(f"{revpar_val:,.0f}", size=16, weight=ft.FontWeight.BOLD, color="#F59E0B")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
            ])
        ], spacing=6)
    )

    cash_card = ft.Container(
        padding=14, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, "#22C55E"),
        content=ft.Column([
            ft.Text("💰 صندوق الوردية الحالية", weight=ft.FontWeight.BOLD, color="#22C55E", size=15),
            ft.Row([
                ft.Text(f"التحصيل: +{inc:,.0f}", color="#22C55E", weight=ft.FontWeight.BOLD, expand=True),
                ft.Text(f"المصروفات: -{exp:,.0f}", color="#EF4444", weight=ft.FontWeight.BOLD, expand=True),
            ]),
            ft.Text(f"صافي الكاشير الفعلي: {net:,.0f} {curr}", size=18, weight=ft.FontWeight.BOLD, color=p.get("text")),
        ], spacing=6)
    )

    notes_rows = conn.execute("SELECT id, room_label, note_text, emp_name FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
    notes_widgets = [
        ft.Row([
            ft.Text(f"• {n[1] + ': ' if n[1] else ''}{n[2]} ({n[3]})", size=12, color=p.get("text"), expand=True),
            ft.IconButton(ft.icons.CHECK_CIRCLE, icon_color="#22C55E", icon_size=18, on_click=lambda e, nid=n[0]: resolve_note(nid))
        ]) for n in notes_rows
    ]

    render_screen([
        nav_header(tr(lang, "cashier_btn"), show_home),
        cash_card, kpi_card, period_card,
        ft.Container(padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("border")),
            content=ft.Column([
                ft.Text("➖ تسجيل مصروف جديد", weight=ft.FontWeight.BOLD, color=p.get("text")),
                ft.Row([exp_amt, exp_note], spacing=8),
                ft.ElevatedButton("إضافة المصروف", icon=ft.icons.REMOVE_CIRCLE_OUTLINE, on_click=add_exp, width=400)
            ], spacing=6)),
        ft.Container(padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("border")),
            content=ft.Column([
                ft.Text("📝 ملاحظات الصيانة والإدارة", weight=ft.FontWeight.BOLD, color=p.get("text")),
                ft.Row([note_room_tf, note_body_tf], spacing=8),
                ft.ElevatedButton("إضافة ملاحظة", icon=ft.icons.NOTE_ADD, on_click=add_shift_note, width=400),
                *notes_widgets
            ], spacing=6)),
        ft.Row([
            ft.ElevatedButton("إرسال تقرير متابعة", icon=ft.icons.SEND, bgcolor="#0284C7", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(False), expand=True, height=45),
            ft.ElevatedButton("تسليم وردية وتصفير", icon=ft.icons.LOCK_CLOCK, bgcolor="#DC2626", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(True), expand=True, height=45),
        ], spacing=8)
    ])
