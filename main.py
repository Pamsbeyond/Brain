import flet as ft
import json, sqlite3, hashlib, os, traceback

def get_db_path():
    # المسار الرسمي الآمن للكتابة في أندرويد
    storage = os.getenv("FLET_APP_STORAGE_DATA")
    if storage and os.path.exists(storage):
        return os.path.join(storage, "user_vault.db")
    return "user_vault.db"

def init_db():
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    for q in [
        "CREATE TABLE IF NOT EXISTS security (id INTEGER PRIMARY KEY, password_hash TEXT)",
        "CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, priority TEXT, reminder_time TEXT, done INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS schedule (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, time_slot TEXT, activity TEXT)",
        "CREATE TABLE IF NOT EXISTS habits (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, streak INTEGER DEFAULT 0, last_done TEXT)",
        "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, target_date TEXT)",
        "CREATE TABLE IF NOT EXISTS expenses (id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, category TEXT, amount REAL, note TEXT)",
        "CREATE TABLE IF NOT EXISTS debts (id INTEGER PRIMARY KEY AUTOINCREMENT, person TEXT, kind TEXT, amount REAL, due_date TEXT)",
        "CREATE TABLE IF NOT EXISTS health_log (id INTEGER PRIMARY KEY, water_cups INTEGER DEFAULT 0, tasbih_total INTEGER DEFAULT 0, last_date TEXT)",
        "CREATE TABLE IF NOT EXISTS journal (id INTEGER PRIMARY KEY AUTOINCREMENT, entry_date TEXT, mood TEXT, note TEXT)",
        "CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, content TEXT)",
        "CREATE TABLE IF NOT EXISTS shopping (id INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT, price REAL, bought INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS passwords (id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT, username TEXT, pass_val TEXT)",
        "CREATE TABLE IF NOT EXISTS vault_photos (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, img_b64 TEXT)"
    ]:
        conn.execute(q)
    conn.commit()
    return conn

hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()

def load_info():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    info_path = os.path.join(base_dir, "client_info.json")
    if os.path.exists(info_path):
        with open(info_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"client_name": "عميلنا العزيز", "app_title": "المساعد الشخصي"}

def main(page: ft.Page):
    try:
        from tools import build_screens
        conn = init_db()
        info = load_info()
        page.title = info["app_title"]
        page.rtl = True
        page.theme_mode = ft.ThemeMode.LIGHT

        def notify(msg):
            page.open(ft.SnackBar(ft.Text(msg)))

        def nav_header(title, back_fn):
            return ft.Row([
                ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=lambda e: back_fn()),
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, expand=True)
            ])

        def wrap_page(*controls):
            page.clean()
            page.padding = 15
            page.scroll = ft.ScrollMode.AUTO
            page.add(*controls)

        def show_home():
            header = ft.Row([
                ft.Image(src="icon.png", width=65, height=65, border_radius=ft.border_radius.all(32.5)),
                ft.Column([
                    ft.Text(f"أهلاً بك، {info['client_name']}", size=20, weight=ft.FontWeight.BOLD),
                    ft.Text("مساعدك الشخصي المتكامل (21 أداة)", size=13, color=ft.Colors.GREY_700)
                ], spacing=2)
            ])
            def card(t, s, ic, bg, fn):
                return ft.Container(bgcolor=bg, padding=16, border_radius=15, on_click=lambda e: fn(), content=ft.Row([
                    ft.Icon(ic, size=34, color="white"),
                    ft.Column([ft.Text(t, size=16, weight=ft.FontWeight.BOLD, color="white"), ft.Text(s, size=11, color="white70")], expand=True),
                    ft.Icon(ft.Icons.ARROW_FORWARD_IOS, size=16, color="white")
                ]))
            wrap_page(header, ft.Divider(height=20), ft.Column([
                card("1. إدارة الوقت والمهام (6 أدوات)", "المهام، بومودورو، الجدول، الأدوية، العادات، العد التنازلي", ft.Icons.ACCESS_TIME_FILLED, "#1E88E5", m_prod),
                card("2. الإدارة المالية والشخصية (4 أدوات)", "المصاريف، الادخار، الديون، حاسبة الزكاة", ft.Icons.ACCOUNT_BALANCE_WALLET, "#43A047", m_fin),
                card("3. الصحة ونمط الحياة (4 أدوات)", "شرب الماء، BMI والسعرات، السبحة، مفكرة الامتنان", ft.Icons.FAVORITE, "#E53935", m_health),
                card("4. الأدوات السريعة والأمان (7 أدوات)", "الملاحظات، التسوق، كلمات المرور، العمر، الوحدات، QR، الصور", ft.Icons.LOCK_PERSON, "#8E24AA", m_tools),
            ], spacing=12), ft.Divider(height=15), ft.TextButton("تغيير كلمة السر", icon=ft.Icons.KEY, on_click=lambda e: show_setup(True)))

        m_prod, m_fin, m_health, m_tools = build_screens(page, conn, notify, nav_header, wrap_page, show_home)

        def fullscreen_auth(controls):
            page.clean()
            page.padding = 0
            page.scroll = None
            bg = ft.Image(src="icon.png", width=page.width or 450, height=page.height or 850, expand=True)
            box = ft.Container(
                content=ft.Column(controls, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12, tight=True),
                bgcolor=ft.Colors.with_opacity(0.88, ft.Colors.WHITE),
                padding=25, margin=20, border_radius=20
            )
            page.add(ft.Stack([bg, ft.Container(content=box, alignment=ft.alignment.center, expand=True)], expand=True))

        def show_setup(reset=False):
            p1 = ft.TextField(label="كلمة السر الجديدة", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            p2 = ft.TextField(label="تأكيد كلمة السر", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="red")
            def save(e):
                if not p1.value or len(p1.value) < 4:
                    err.value = "4 أحرف/أرقام على الأقل"; page.update(); return
                if p1.value != p2.value:
                    err.value = "غير متطابقتين"; page.update(); return
                conn.execute("INSERT OR REPLACE INTO security (id, password_hash) VALUES (1, ?)", (hash_pw(p1.value),))
                conn.commit()
                show_home()
            fullscreen_auth([
                ft.Text("تعيين كلمة سر" if reset else f"مرحباً {info['client_name']}!", size=22, weight=ft.FontWeight.BOLD),
                p1, p2, err, ft.ElevatedButton("حفظ ودخول", on_click=save, width=220, height=45)
            ])

        def show_login(saved_h):
            pw = ft.TextField(label="كلمة السر", password=True, can_reveal_password=True, text_align=ft.TextAlign.CENTER)
            err = ft.Text("", color="red")
            def login(e):
                if pw.value and hash_pw(pw.value) == saved_h:
                    show_home()
                else:
                    err.value = "كلمة السر غير صحيحة"; page.update()
            fullscreen_auth([
                ft.Text(info["app_title"], size=22, weight=ft.FontWeight.BOLD),
                pw, err, ft.ElevatedButton("فتح التطبيق", on_click=login, width=220, height=45)
            ])

        row = conn.execute("SELECT password_hash FROM security WHERE id=1").fetchone()
        if row and row[0]:
            show_login(row[0])
        else:
            show_setup()

    except Exception as e:
        page.clean()
        page.scroll = ft.ScrollMode.AUTO
        page.add(
            ft.Text("حدث خطأ أثناء تشغيل التطبيق:", color="red", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(traceback.format_exc(), color="black", size=12, selectable=True)
        )

if __name__ == "__main__":
    ft.app(main)
