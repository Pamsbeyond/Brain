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
        h_name = get_setting(conn, "hotel_name", info.get("hotel_name", "Hotel"))
        mgr = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
        msg = f"*{lbl} - {h_name}*\nIncome: {p_inc:,.0f} {curr}\nExpenses: {p_exp:,.0f} {curr}\nNet: {(p_inc - p_exp):,.0f} {curr}"
        page.set_clipboard(msg)
        page.launch_url(build_whatsapp_url(mgr, msg))
        notify("Report Copied & WhatsApp Opened!")

    period_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("border")),
        content=ft.Column([
            ft.Text("Financial Summary (7d / 30d)", weight=ft.FontWeight.BOLD, color=p.get("accent"), size=13),
            ft.Row([
                ft.Text(f"7d: +{inc_7d:,.0f} | -{exp_7d:,.0f} = {(inc_7d - exp_7d):,.0f} {curr}", size=12, color=p.get("text"), expand=True),
                ft.IconButton(ft.icons.SEND, icon_color="#22C55E", icon_size=18, on_click=lambda e: send_rep("7 Days Report", inc_7d, exp_7d))
            ]),
            ft.Row([
                ft.Text(f"30d: +{inc_30d:,.0f} | -{exp_30d:,.0f} = {(inc_30d - exp_30d):,.0f} {curr}", size=12, color=p.get("text"), expand=True),
                ft.IconButton(ft.icons.SEND, icon_color="#38BDF8", icon_size=18, on_click=lambda e: send_rep("30 Days Report", inc_30d, exp_30d))
            ])
        ], spacing=4)
    )

    all_r = conn.execute("SELECT room_no, status, rate FROM rooms").fetchall()
    tot_r = max(1, len(all_r))
    occ_r = [r for r in all_r if r[1] == "occupied"]
    occ_cnt = len(occ_r)
    occ_pct = (occ_cnt / tot_r) * 100.0
    occ_rev = sum(float(r[2] or 0) + get_room_charges_total(conn, r[0]) for r in occ_r)
    adr_val = (occ_rev / occ_cnt) if occ_cnt > 0 else 0.0
    revpar_val = occ_rev / tot_r

    occ_rows = conn.execute("SELECT room_no, room_label, floor_name, guest_name, rate, paid FROM rooms WHERE status='occupied'").fetchall()
    unpaid_list = []
    for r_no, r_lbl, r_flr, g_name, r_rate, r_paid in occ_rows:
        ext_c = get_room_charges_total(conn, r_no)
        rem = max(0.0, (float(r_rate or 0) + ext_c) - float(r_paid or 0))
        if rem > 0:
            lbl = f"{(r_lbl or f'Room {r_no}')} ({r_flr or ''})".strip()
            unpaid_list.append((lbl, g_name or "Guest", rem))
    exp_amt = ft.TextField(label="Expense", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    exp_note = ft.TextField(label="Note", expand=True)
    note_room_tf = ft.TextField(label="Room", expand=True)
    note_body_tf = ft.TextField(label="Maintenance Note", expand=True)

    def refresh():
        open_cashier_screen(page, conn, info, state, p, curr, notify, render_screen, nav_header, show_home)

    def add_exp(e):
        try:
            val = float(exp_amt.value or 0)
        except ValueError:
            return notify("Invalid amount")
        if val <= 0:
            return
        conn.execute("INSERT INTO transactions (emp_name, kind, amount, room_no, note, created_at) VALUES (?,?,?,?,?,?)",
            (state.get("active_emp"), "expense", val, 0, (exp_note.value or "").strip() or "Expense", datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        notify("Saved")
        refresh()

    def add_shift_note(e):
        txt = (note_body_tf.value or "").strip()
        if not txt:
            return notify("Write note first")
        conn.execute("INSERT INTO shift_notes (emp_name, room_label, note_text, created_at) VALUES (?,?,?,?)",
            (state.get("active_emp") or "", (note_room_tf.value or "").strip(), txt, datetime.now().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        notify("Note Added")
        refresh()

    def resolve_note(nid):
        conn.execute("UPDATE shift_notes SET is_resolved=1 WHERE id=?", (nid,))
        conn.commit()
        refresh()

    def build_pdf_and_send(is_handover=False):
        hotel_name = get_setting(conn, "hotel_name", info.get("hotel_name", "Hotel"))
        mgr_wa = get_setting(conn, "manager_whatsapp", info.get("manager_whatsapp", ""))
        txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 20").fetchall()
        active_notes = conn.execute("SELECT room_label, note_text, emp_name FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
        recent_logs = conn.execute("SELECT room_no, guest_name, national_id, check_in_date FROM gov_logs ORDER BY id DESC LIMIT 15").fetchall()
        pdf_name = f"shift_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        pdf_path = os.path.join(get_storage_dir(), pdf_name)
        try:
            generate_shift_pdf(pdf_path, hotel_name, get_logo_path(conn), state.get("active_emp") or "", inc, exp, net, txs, unpaid_list, active_notes, recent_logs)
        except Exception as ex:
            return notify(f"Error: {ex}")
        if is_handover:
            conn.execute("INSERT INTO handovers (from_emp, cash_amount, note, created_at) VALUES (?,?,?,?)",
                (state.get("active_emp"), net, f"Handover {net}", datetime.now().strftime("%Y-%m-%d %H:%M")))
            conn.commit()
        summary_msg = f"Report - {hotel_name}\nOcc: {occ_pct:.1f}% | ADR: {adr_val:,.0f} | RevPAR: {revpar_val:,.0f}\nIncome: {inc:,.0f} {curr} | Exp: {exp:,.0f} {curr} | Net: {net:,.0f} {curr}"
        page.set_clipboard(summary_msg)
        page.launch_url(build_whatsapp_url(mgr_wa, summary_msg))
        notify("Report Copied & WhatsApp Opened!")
        if is_handover:
            show_home()

    kpi_card = ft.Container(
        padding=12, bgcolor=p.get("card"), border_radius=10, border=ft.border.all(1, p.get("accent")),
        content=ft.Column([
            ft.Text(tr(lang, "kpi_title"), weight=ft.FontWeight.BOLD, color=p.get("accent"), size=14),
            ft.Row([
                ft.Column([ft.Text(tr(lang, "occ_rate"), size=11, color=p.get("sub")), ft.Text(f"{occ_pct:.1f}%", size=16, weight=ft.FontWeight.BOLD, color="#22C55E")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                ft.Column([ft.Text(tr(lang, "adr_lbl"), size=11, color=p.get("sub")), ft.Text(f"{adr_val:,.0f}", size=16, weight=ft.FontWeight.BOLD, color="#38BDF8")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                ft.Column([ft.Text(tr(lang, "revpar_lbl"), size=11, color=p.get("sub")), ft.Text(f"{revpar_val:,.0f}", size=16, weight=ft.FontWeight.BOLD, color="#FACC15")], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
            ])
        ], spacing=8)
    )

    unpaid_widgets = [ft.Container(padding=8, bgcolor="#451A03", border_radius=8, content=ft.Text(f"{u[0]} ({u[1]}): {u[2]:,.0f} {curr}", color="#FDE68A", size=12)) for u in unpaid_list]
    notes_rows = conn.execute("SELECT id, room_label, note_text, emp_name, created_at FROM shift_notes WHERE is_resolved=0 ORDER BY id DESC").fetchall()
    notes_widgets = [ft.Container(padding=8, bgcolor=p.get("card"), border_radius=8, content=ft.Row([ft.Text(f"{n[1]}: {n[2]} ({n[3]})", color=p.get("text"), size=12, expand=True), ft.IconButton(ft.icons.CHECK_CIRCLE_OUTLINE, icon_color="#22C55E", on_click=lambda e, nid=n[0]: resolve_note(nid))])) for n in notes_rows]
    txs = conn.execute("SELECT emp_name, kind, amount, note FROM transactions ORDER BY id DESC LIMIT 15").fetchall()
    tx_list = [ft.Container(padding=8, bgcolor=p.get("card"), border_radius=8, content=ft.Text(f"{'+' if t[1]=='income' else '-'} {t[2]:,.0f} {curr} | {t[3]} ({t[0]})", color="#22C55E" if t[1]=="income" else "#F87171", size=12)) for t in txs]

    render_screen([
        nav_header(tr(lang, "cashier_btn"), show_home),
        kpi_card,
        period_card,
        ft.Container(padding=14, bgcolor=p.get("card"), border_radius=10, content=ft.Column([
            ft.Text(f"{tr(lang, 'income_lbl')} {inc:,.0f} {curr}", color="#22C55E", size=16, weight=ft.FontWeight.BOLD),
            ft.Text(f"{tr(lang, 'expense_lbl')} {exp:,.0f} {curr}", color="#F87171", size=16, weight=ft.FontWeight.BOLD),
            ft.Divider(),
            ft.Text(f"{tr(lang, 'net_lbl')} {net:,.0f} {curr}", color=p.get("accent"), size=18, weight=ft.FontWeight.BOLD)
        ])),
        ft.Row([
            ft.ElevatedButton(tr(lang, "pdf_mgr"), icon=ft.icons.PICTURE_AS_PDF, bgcolor="#0284C7", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(False), expand=True),
            ft.ElevatedButton(tr(lang, "handover_btn"), icon=ft.icons.SEND, bgcolor="#2563EB", color="#FFFFFF", on_click=lambda e: build_pdf_and_send(True), expand=True),
        ], spacing=8),
        *unpaid_widgets,
        ft.Row([exp_amt, exp_note], spacing=8),
        ft.ElevatedButton("Add Expense / تسجيل مصروف", on_click=add_exp, width=400),
        ft.Row([note_room_tf, note_body_tf], spacing=8),
        ft.ElevatedButton("Add Note / إضافة ملاحظة", icon=ft.icons.NOTE_ADD, on_click=add_shift_note, width=400),
        *notes_widgets,
        *tx_list
    ])
 
