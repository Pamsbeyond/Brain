import flet as ft
import json
import sqlite3
import hashlib
import os

# إعداد قاعدة البيانات المحلية لحفظ كلمة سر الزبون على هاتفه
def init_db():
    conn = sqlite3.connect("user_vault.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS security (
            id INTEGER PRIMARY KEY,
            password_hash TEXT
        )
    """)
    conn.commit()
    conn.close()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def get_saved_password():
    conn = sqlite3.connect("user_vault.db")
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM security WHERE id = 1")
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def save_new_password(password):
    conn = sqlite3.connect("user_vault.db")
    cursor = conn.cursor()
    hashed = hash_password(password)
    cursor.execute("INSERT OR REPLACE INTO security (id, password_hash) VALUES (1, ?)", (hashed,))
    conn.commit()
    conn.close()

# قراءة بيانات الزبون من ملف الإعدادات
def load_client_info():
    if os.path.exists("client_info.json"):
        with open("client_info.json", "r", encoding="utf-8") as f:
            return json.load(f)
    return {"client_name": "عميلنا العزيز", "app_title": "المساعد الشخصي"}

def main(page: ft.Page):
    init_db()
    client_data = load_client_info()
    
    page.title = client_data["app_title"]
    page.rtl = True  # تفعيل اللغة العربية من اليمين لليسار
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 20
    page.scroll = ft.ScrollMode.AUTO

    # --- الشاشة الرئيسية (تظهر بعد إدخال كلمة السر) ---
    def show_home_screen():
        page.clean()
        
        # ترويسة التطبيق بصورة واسم الزبون
        header = ft.Row(
            controls=[
                ft.Image(
                    src="icon.png",
                    width=65,
                    height=65,
                    fit=ft.ImageFit.COVER,
                    border_radius=ft.border_radius.all(32.5),
                ),
                ft.Column(
                    controls=[
                        ft.Text(f"أهلاً بك، {client_data['client_name']}", size=20, weight=ft.FontWeight.BOLD),
                        ft.Text("مساعدك الشخصي الذكي جاهز لخدمتك", size=13, color=ft.colors.GREY_700),
                    ],
                    spacing=2,
                )
            ],
            alignment=ft.MainAxisAlignment.START,
        )

        # بطاقات الأقسام الأربعة الرئيسية
        def create_section_card(title, subtitle, icon_name, color_hex):
            return ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Icon(icon_name, size=35, color=ft.colors.WHITE),
                        ft.Column(
                            controls=[
                                ft.Text(title, size=17, weight=ft.FontWeight.BOLD, color=ft.colors.WHITE),
                                ft.Text(subtitle, size=12, color=ft.colors.WHITE70),
                            ],
                            expand=True,
                        ),
                        ft.Icon(ft.icons.ARROW_FORWARD_IOS, size=18, color=ft.colors.WHITE),
                    ]
                ),
                bgcolor=color_hex,
                padding=18,
                border_radius=15,
                on_click=lambda e: page.show_snack_bar(ft.SnackBar(ft.Text(f"قريباً: سنضيف أدوات {title}"))),
            )

        sections = ft.Column(
            controls=[
                create_section_card("1. إدارة الوقت والمهام", "المهام، بومودورو، الجدول، العادات، العد التنازلي", ft.icons.ACCESS_TIME_FILLED, "#1E88E5"),
                create_section_card("2. الإدارة المالية والشخصية", "المصاريف، الادخار، الديون، حاسبة الزكاة", ft.icons.ACCOUNT_BALANCE_WALLET, "#43A047"),
                create_section_card("3. الصحة ونمط الحياة", "شرب الماء، السعرات، السبحة، مفكرة الامتنان", ft.icons.FAVORITE, "#E53935"),
                create_section_card("4. الأدوات السريعة والأمان", "الملاحظات المشفرة، التسوق، QR، خزنة الصور", ft.icons.LOCK_PERSON, "#8E24AA"),
            ],
            spacing=12,
        )

        # زر تغيير كلمة السر
        change_pass_btn = ft.TextButton(
            text="تغيير كلمة السر الخاصة بالتطبيق",
            icon=ft.icons.KEY,
            on_click=lambda e: show_setup_password_screen(is_reset=True)
        )

        page.add(header, ft.Divider(height=25), sections, ft.Divider(height=20), change_pass_btn)

    # --- شاشة إنشاء كلمة سر لأول مرة (أو تغييرها) ---
    def show_setup_password_screen(is_reset=False):
        page.clean()
        title_text = "تعيين كلمة سر جديدة" if is_reset else f"مرحباً {client_data['client_name']}!"
        sub_text = "أدخل كلمة السر الجديدة لحماية بياناتك:" if is_reset else "بما أن هذه هي المرة الأولى لفتح التطبيق، يرجى إنشاء كلمة سر خاصة بك:"

        pass_input = ft.TextField(label="كلمة السر الجديدة", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
        confirm_input = ft.TextField(label="تأكيد كلمة السر", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
        error_text = ft.Text("", color=ft.colors.RED)

        def on_save_click(e):
            if len(pass_input.value) < 4:
                error_text.value = "يجب أن تكون كلمة السر 4 أحرف أو أرقام على الأقل."
                page.update()
                return
            if pass_input.value != confirm_input.value:
                error_text.value = "كلمتا السر غير متطابقتين!"
                page.update()
                return
            save_new_password(pass_input.value)
            show_home_screen()

        page.add(
            ft.Column(
                controls=[
                    ft.Image(src="icon.png", width=100, height=100, border_radius=50),
                    ft.Text(title_text, size=22, weight=ft.FontWeight.BOLD),
                    ft.Text(sub_text, size=14, text_align=ft.TextAlign.CENTER, color=ft.colors.GREY_700),
                    pass_input,
                    confirm_input,
                    error_text,
                    ft.ElevatedButton("حفظ ودخول التطبيق", on_click=on_save_click, width=250, height=45),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=15,
            )
        )

    # --- شاشة تسجيل الدخول (عند فتح التطبيق لاحقاً) ---
    def show_login_screen(saved_hash):
        page.clean()
        pass_input = ft.TextField(label="أدخل كلمة السر", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
        error_text = ft.Text("", color=ft.colors.RED)

        def on_login_click(e):
            if hash_password(pass_input.value) == saved_hash:
                show_home_screen()
            else:
                error_text.value = "كلمة السر غير صحيحة، حاول مرة أخرى."
                page.update()

        page.add(
            ft.Column(
                controls=[
                    ft.Image(src="icon.png", width=100, height=100, border_radius=50),
                    ft.Text(client_data["app_title"], size=22, weight=ft.FontWeight.BOLD),
                    ft.Text("التطبيق محمي بكلمة سر خاصة", size=14, color=ft.colors.GREY_700),
                    pass_input,
                    error_text,
                    ft.ElevatedButton("فتح التطبيق", on_click=on_login_click, width=250, height=45),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=15,
            )
        )

    # التحقق مما إذا كان الزبون قد أنشأ كلمة سر مسبقاً أم لا
    saved_pass = get_saved_password()
    if saved_pass:
        show_login_screen(saved_pass)
    else:
        show_setup_password_screen()

ft.app(target=main)
