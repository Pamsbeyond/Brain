import flet as ft
from datetime import datetime, timedelta
from db import get_setting
from tools import build_whatsapp_url

def build_period_card(page, conn, info, p, curr, notify):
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

    return ft.Container(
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
