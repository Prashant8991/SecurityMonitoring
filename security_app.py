import pyodbc
import re
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
import tkinter.font as tkfont
from datetime import datetime
import sys

# Try to import bcrypt, show error if not available
try:
    import bcrypt
    BCRYPT_AVAILABLE = True
except ImportError:
    BCRYPT_AVAILABLE = False
    print("WARNING: bcrypt module not found. Please install it using: pip install bcrypt")

# Global variables
conn = None
cursor = None
current_user_id = None
current_username = None
current_user_role = None
is_blocked = False

# ----------------------------
# Premium SOC theme (dark, high-contrast, designer-grade)
# ----------------------------
THEME = {
    # Core surfaces — deep space / slate
    "bg": "#080c14",
    "header": "#0c1222",
    "surface": "#0e1628",
    "surface2": "#0a101c",
    "border": "#1e3a5f",
    # Text
    "text": "#f0f4fc",
    "muted": "#7c8fac",
    # Accents — electric cyan + violet
    "accent": "#00d9ff",
    "accent_soft": "#00b8d9",
    "primary": "#a78bfa",
    "primary_hover": "#c4b5fd",
    "success": "#10b981",
    "success_hover": "#34d399",
    "danger": "#f43f5e",
    "danger_hover": "#fb7185",
    "warning": "#f59e0b",
    "gold": "#eab308",
}

# Map the app's older hardcoded hex colors → premium palette
_LEGACY_COLOR_MAP = {
    "#0d1117": THEME["bg"],
    "#161b22": THEME["header"],
    "#21262d": THEME["surface"],
    "#30363d": THEME["border"],
    "#58a6ff": THEME["accent"],
    "#8b949e": THEME["muted"],
    "#ffffff": THEME["text"],
    "#238636": THEME["success"],
    "#2ea043": THEME["success_hover"],
    "#1f6feb": THEME["primary"],
    "#388bfd": THEME["primary_hover"],
    "#da3633": THEME["danger"],
    "#f85149": THEME["danger_hover"],
    "#f79000": THEME["warning"],
}


def _map_color(value):
    if not isinstance(value, str):
        return value
    key = value.strip().lower()
    return _LEGACY_COLOR_MAP.get(key, value)


def _map_font(font_value):
    # Unify fonts to Segoe UI on Windows for a more modern look
    if isinstance(font_value, (tuple, list)) and font_value:
        family = font_value[0]
        if isinstance(family, str) and family.strip().lower() == "arial":
            return ("Segoe UI", *font_value[1:])
    return font_value


def _patch_widget_kwargs(kwargs):
    # Common tkinter option keys we use throughout this app
    color_keys = {
        "bg",
        "background",
        "fg",
        "foreground",
        "activebackground",
        "activeforeground",
        "highlightbackground",
        "highlightcolor",
        "insertbackground",
        "selectbackground",
        "selectforeground",
    }
    for k in list(kwargs.keys()):
        if k in color_keys:
            kwargs[k] = _map_color(kwargs[k])
        elif k == "font":
            kwargs[k] = _map_font(kwargs[k])
    return kwargs


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(r, g, b):
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def _adjust_hex(hex_color, factor=0.08):
    """Lighten (>0) or darken (<0) a hex color by factor."""
    if not isinstance(hex_color, str) or not hex_color.startswith("#") or len(hex_color) != 7:
        return hex_color
    r, g, b = _hex_to_rgb(hex_color)
    if factor >= 0:
        r = int(r + (255 - r) * factor)
        g = int(g + (255 - g) * factor)
        b = int(b + (255 - b) * factor)
    else:
        f = abs(factor)
        r = int(r * (1 - f))
        g = int(g * (1 - f))
        b = int(b * (1 - f))
    return _rgb_to_hex(r, g, b)


# Preserve originals before monkeypatching
_TK_FRAME = tk.Frame
_TK_LABEL = tk.Label
_TK_BUTTON = tk.Button
_TK_ENTRY = tk.Entry
_TK_TOPLEVEL = tk.Toplevel


class ModernFrame(_TK_FRAME):
    def __init__(self, master=None, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        super().__init__(master, cnf, **kw)

    def configure(self, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        return super().configure(cnf, **kw)

    config = configure


class ModernLabel(_TK_LABEL):
    def __init__(self, master=None, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        super().__init__(master, cnf, **kw)

    def configure(self, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        return super().configure(cnf, **kw)

    config = configure


class ModernEntry(_TK_ENTRY):
    def __init__(self, master=None, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)

        kw.setdefault("relief", tk.FLAT)
        kw.setdefault("bd", 2)
        kw.setdefault("highlightthickness", 2)
        kw.setdefault("bg", THEME["surface2"])
        kw.setdefault("fg", THEME["text"])
        kw.setdefault("insertbackground", THEME["accent"])
        kw.setdefault("highlightbackground", THEME["border"])
        kw.setdefault("highlightcolor", THEME["accent"])

        super().__init__(master, cnf, **kw)

        # Subtle focus ring
        def _on_focus_in(_e):
            try:
                self.configure(highlightbackground=THEME["accent"])
            except Exception:
                pass

        def _on_focus_out(_e):
            try:
                self.configure(highlightbackground=THEME["border"])
            except Exception:
                pass

        self.bind("<FocusIn>", _on_focus_in, add=True)
        self.bind("<FocusOut>", _on_focus_out, add=True)

    def configure(self, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        return super().configure(cnf, **kw)

    config = configure


class ModernButton(_TK_BUTTON):
    def __init__(self, master=None, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)

        kw.setdefault("relief", tk.FLAT)
        kw.setdefault("bd", 0)
        kw.setdefault("cursor", "hand2")
        kw.setdefault("activeforeground", kw.get("fg", "white"))

        super().__init__(master, cnf, **kw)

        # Automatic hover (unless caller manually overrides later)
        normal_bg = self.cget("bg")
        hover_bg = self.cget("activebackground") or _adjust_hex(normal_bg, 0.10)

        def _enter(_e):
            try:
                if str(self.cget("state")) != "disabled":
                    self.configure(bg=hover_bg)
            except Exception:
                pass

        def _leave(_e):
            try:
                self.configure(bg=normal_bg)
            except Exception:
                pass

        self.bind("<Enter>", _enter, add=True)
        self.bind("<Leave>", _leave, add=True)

    def configure(self, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        return super().configure(cnf, **kw)

    config = configure


class ModernToplevel(_TK_TOPLEVEL):
    def __init__(self, master=None, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        super().__init__(master, cnf, **kw)

    def configure(self, cnf=None, **kw):
        cnf = cnf or {}
        _patch_widget_kwargs(cnf)
        _patch_widget_kwargs(kw)
        return super().configure(cnf, **kw)

    config = configure


# Monkeypatch the common widgets used everywhere in this file
tk.Frame = ModernFrame
tk.Label = ModernLabel
tk.Entry = ModernEntry
tk.Button = ModernButton
tk.Toplevel = ModernToplevel


def setup_modern_ui():
    """Apply global fonts + ttk styling once after root is created."""
    # Fonts
    try:
        base_family = "Segoe UI"
        default_font = tkfont.nametofont("TkDefaultFont")
        default_font.configure(family=base_family, size=10)
        tkfont.nametofont("TkTextFont").configure(family=base_family, size=10)
        tkfont.nametofont("TkMenuFont").configure(family=base_family, size=10)
        tkfont.nametofont("TkHeadingFont").configure(family=base_family, size=11, weight="bold")
    except Exception:
        pass

    # ttk (Notebook / Treeview) dark styling
    try:
        style = ttk.Style(root)
        style.theme_use("clam")

        style.configure("TNotebook", background=THEME["bg"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=THEME["surface"],
            foreground=THEME["muted"],
            padding=[20, 12],
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", THEME["header"]), ("active", THEME["header"])],
            foreground=[("selected", THEME["text"]), ("active", THEME["text"])],
        )

        style.configure(
            "Dark.Treeview",
            background=THEME["surface2"],
            fieldbackground=THEME["surface2"],
            foreground=THEME["text"],
            rowheight=30,
            borderwidth=0,
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", THEME["primary_hover"])],
            foreground=[("selected", THEME["bg"])],
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=THEME["header"],
            foreground=THEME["text"],
            relief="flat",
            padding=(10, 8),
        )
        style.map("Dark.Treeview.Heading", background=[("active", THEME["surface"])])
    except Exception:
        pass

# Initialize database connection
def init_database_connection():
    """Initialize database connection with error handling"""
    global conn, cursor
    try:
        conn = pyodbc.connect(
            "Driver={SQL Server};"
            "Server=PRASHANT\\SQLEXPRESS;"
            "Database=SecurityMonitoring;"
            "Trusted_Connection=yes;"
        )
        cursor = conn.cursor()
        return True
    except Exception as e:
        error_msg = f"Database Connection Error:\n\n{str(e)}\n\nPlease check:\n1. SQL Server is running\n2. Database 'SecurityMonitoring' exists\n3. Server name is correct"
        messagebox.showerror("Database Error", error_msg)
        return False

# Initialize database - add role column and access_requests table if they don't exist
def init_database():
    """Initialize database schema"""
    if not conn or not cursor:
        return False
    
    try:
        # Check if role column exists, if not add it
        cursor.execute("""
            IF NOT EXISTS (
                SELECT * FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_NAME = 'users' AND COLUMN_NAME = 'role'
            )
            BEGIN
                ALTER TABLE users ADD role VARCHAR(20) DEFAULT 'user'
            END
        """)
        conn.commit()
        
        # Set admin user role if not already set
        cursor.execute("UPDATE users SET role = 'admin' WHERE username = 'admin'")
        conn.commit()
        
        # Create access_requests table if it doesn't exist
        cursor.execute("""
            IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'access_requests')
            BEGIN
                CREATE TABLE access_requests (
                    req_id INT PRIMARY KEY IDENTITY(1,1),
                    user_id INT NOT NULL,
                    reason NVARCHAR(500) NOT NULL,
                    req_time DATETIME DEFAULT GETDATE(),
                    status VARCHAR(20) DEFAULT 'pending',
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            END
        """)
        conn.commit()
        
        # Migrate existing plaintext passwords to bcrypt (one-time migration)
        if BCRYPT_AVAILABLE:
            try:
                cursor.execute("SELECT user_id, password FROM users WHERE password NOT LIKE '$2b$%'")
                users_to_migrate = cursor.fetchall()
                
                for user_id, plain_password in users_to_migrate:
                    if plain_password:  # Only migrate if password exists
                        hashed = bcrypt.hashpw(plain_password.encode('utf-8'), bcrypt.gensalt())
                        cursor.execute("UPDATE users SET password = ? WHERE user_id = ?", 
                                     (hashed.decode('utf-8'), user_id))
                
                conn.commit()
            except Exception as e:
                print(f"Password migration note: {e}")
        
        return True
    except Exception as e:
        print(f"Database initialization note: {e}")
        return False

def show_login_page():
    """Show the login page with dark SOC theme"""
    clear_window()
    
    container = tk.Frame(root, bg=THEME["bg"])
    container.pack(fill=tk.BOTH, expand=True)
    
    # Header section
    header_frame = tk.Frame(container, bg=THEME["header"], height=140)
    header_frame.pack(fill=tk.X)
    header_frame.pack_propagate(False)

    # Centered block: icon + title + subtitle — aligned and spaced
    header_inner = tk.Frame(header_frame, bg=THEME["header"])
    header_inner.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

    tk.Label(
        header_inner,
        text="🛡️",
        font=("Segoe UI", 42),
        bg=THEME["header"],
        fg=THEME["accent"]
    ).pack(pady=(0, 4))

    tk.Label(
        header_inner,
        text="Security Operations Center",
        font=("Segoe UI", 26, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack()

    tk.Label(
        header_inner,
        text="Database-Centric Security Event Monitoring System",
        font=("Segoe UI", 11),
        bg=THEME["header"],
        fg=THEME["muted"]
    ).pack(pady=(6, 0))
    
    # Login card — premium panel
    login_card = tk.Frame(container, bg=THEME["surface"], relief=tk.FLAT, bd=0)
    login_card.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
    login_card.config(padx=56, pady=44)

    title_label = tk.Label(
        login_card,
        text="🔐 Authentication Required",
        font=("Segoe UI", 20, "bold"),
        bg=THEME["surface"],
        fg=THEME["text"]
    )
    title_label.pack(pady=(0, 10))

    subtitle_label = tk.Label(
        login_card,
        text="Enter your credentials to access the system",
        font=("Segoe UI", 10),
        bg=THEME["surface"],
        fg=THEME["muted"]
    )
    subtitle_label.pack(pady=(0, 30))

    user_label_frame = tk.Frame(login_card, bg=THEME["surface"])
    user_label_frame.pack(fill=tk.X, pady=(0, 8))

    tk.Label(
        user_label_frame,
        text="👤 Username",
        font=("Segoe UI", 11, "bold"),
        bg=THEME["surface"],
        fg=THEME["accent"],
        anchor="w"
    ).pack(side=tk.LEFT)

    global entry_user
    entry_user = tk.Entry(
        login_card,
        font=("Segoe UI", 12),
        width=30,
        relief=tk.FLAT,
        bd=2,
        bg=THEME["surface2"],
        fg=THEME["text"],
        insertbackground=THEME["accent"],
        highlightthickness=2,
        highlightbackground=THEME["border"],
        highlightcolor=THEME["accent"]
    )
    entry_user.pack(pady=(0, 20), ipady=8)
    entry_user.bind('<FocusIn>', lambda e: entry_user.config(highlightbackground=THEME["accent"]))
    entry_user.bind('<FocusOut>', lambda e: entry_user.config(highlightbackground=THEME["border"]))
    entry_user.bind('<Return>', lambda e: entry_pass.focus_set())

    pass_label_frame = tk.Frame(login_card, bg=THEME["surface"])
    pass_label_frame.pack(fill=tk.X, pady=(0, 8))

    tk.Label(
        pass_label_frame,
        text="🔒 Password",
        font=("Segoe UI", 11, "bold"),
        bg=THEME["surface"],
        fg=THEME["accent"],
        anchor="w"
    ).pack(side=tk.LEFT)

    global entry_pass
    entry_pass = tk.Entry(
        login_card,
        font=("Segoe UI", 12),
        width=30,
        show="*",
        relief=tk.FLAT,
        bd=2,
        bg=THEME["surface2"],
        fg=THEME["text"],
        insertbackground=THEME["accent"],
        highlightthickness=2,
        highlightbackground=THEME["border"],
        highlightcolor=THEME["accent"]
    )
    entry_pass.pack(pady=(0, 25), ipady=8)
    entry_pass.bind('<FocusIn>', lambda e: entry_pass.config(highlightbackground=THEME["accent"]))
    entry_pass.bind('<FocusOut>', lambda e: entry_pass.config(highlightbackground=THEME["border"]))
    entry_pass.bind('<Return>', lambda e: login())

    login_btn = tk.Button(
        login_card,
        text="🚀 Sign In",
        command=login,
        font=("Segoe UI", 13, "bold"),
        bg=THEME["success"],
        fg="white",
        width=25,
        height=2,
        relief=tk.FLAT,
        cursor="hand2",
        activebackground=THEME["success_hover"],
        activeforeground="white",
        bd=0
    )
    login_btn.pack(pady=(0, 15))

    def on_login_enter(e):
        login_btn.config(bg=THEME["success_hover"])
    def on_login_leave(e):
        login_btn.config(bg=THEME["success"])
    login_btn.bind("<Enter>", on_login_enter)
    login_btn.bind("<Leave>", on_login_leave)

    divider_frame = tk.Frame(login_card, bg=THEME["surface"])
    divider_frame.pack(fill=tk.X, pady=(5, 15))

    tk.Frame(divider_frame, bg=THEME["border"], height=1).pack(fill=tk.X, side=tk.LEFT, expand=True, padx=(0, 10))
    tk.Label(
        divider_frame,
        text="OR",
        font=("Segoe UI", 9),
        bg=THEME["surface"],
        fg=THEME["muted"]
    ).pack(side=tk.LEFT)
    tk.Frame(divider_frame, bg=THEME["border"], height=1).pack(fill=tk.X, side=tk.LEFT, expand=True, padx=(10, 0))

    create_btn = tk.Button(
        login_card,
        text="✨ Create New Account",
        command=show_create_account,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["primary"],
        fg="white",
        width=25,
        height=2,
        relief=tk.FLAT,
        cursor="hand2",
        activebackground=THEME["primary_hover"],
        activeforeground="white",
        bd=0
    )
    create_btn.pack()

    def on_create_enter(e):
        create_btn.config(bg=THEME["primary_hover"])
    def on_create_leave(e):
        create_btn.config(bg=THEME["primary"])
    create_btn.bind("<Enter>", on_create_enter)
    create_btn.bind("<Leave>", on_create_leave)
    
    # Focus on username field
    entry_user.focus_set()

def show_create_account():
    """Show create account window with dark theme"""
    create_window = tk.Toplevel(root)
    create_window.title("✨ Create New Account")
    create_window.geometry("500x650")
    create_window.configure(bg="#0d1117")
    create_window.transient(root)
    create_window.grab_set()
    create_window.resizable(False, False)
    
    # Center the window
    create_window.update_idletasks()
    x = (create_window.winfo_screenwidth() // 2) - (500 // 2)
    y = (create_window.winfo_screenheight() // 2) - (650 // 2)
    create_window.geometry(f"500x650+{x}+{y}")
    
    # Main container
    main_container = tk.Frame(create_window, bg="#0d1117")
    main_container.pack(fill=tk.BOTH, expand=True)
    
    # Header section
    header_frame = tk.Frame(main_container, bg="#161b22", height=120)
    header_frame.pack(fill=tk.X)
    header_frame.pack_propagate(False)
    
    title_frame = tk.Frame(header_frame, bg="#161b22")
    title_frame.pack(expand=True)
    
    tk.Label(
        title_frame,
        text="✨",
        font=("Arial", 30),
        bg="#161b22",
        fg="#58a6ff"
    ).pack()
    
    tk.Label(
        title_frame,
        text="Create Your Account",
        font=("Segoe UI", 22, "bold"),
        bg="#161b22",
        fg="#ffffff"
    ).pack(pady=(5, 0))
    
    tk.Label(
        title_frame,
        text="Join our secure platform",
        font=("Segoe UI", 10),
        bg="#161b22",
        fg="#8b949e"
    ).pack(pady=(3, 0))
    
    # Form container
    form_container = tk.Frame(main_container, bg="#21262d", relief=tk.FLAT, bd=0)
    form_container.pack(fill=tk.BOTH, expand=True, padx=30, pady=20)
    
    inner_frame = tk.Frame(form_container, bg="#21262d")
    inner_frame.pack(fill=tk.BOTH, expand=True, padx=35, pady=30)
    
    # Username field
    user_label_frame = tk.Frame(inner_frame, bg="#21262d")
    user_label_frame.pack(fill=tk.X, pady=(0, 8))
    
    tk.Label(
        user_label_frame,
        text="👤 Username",
        font=("Segoe UI", 11, "bold"),
        bg="#21262d",
        fg="#58a6ff",
        anchor="w"
    ).pack(side=tk.LEFT)
    
    entry_new_user = tk.Entry(
        inner_frame,
        font=("Segoe UI", 12),
        width=35,
        relief=tk.FLAT,
        bd=2,
        bg="#0d1117",
        fg="#ffffff",
        insertbackground="#58a6ff",
        highlightthickness=2,
        highlightbackground="#30363d",
        highlightcolor="#58a6ff"
    )
    entry_new_user.pack(pady=(0, 20), ipady=8)
    entry_new_user.bind('<FocusIn>', lambda e: entry_new_user.config(highlightbackground="#58a6ff"))
    entry_new_user.bind('<FocusOut>', lambda e: entry_new_user.config(highlightbackground="#30363d"))
    entry_new_user.bind('<Return>', lambda e: entry_new_pass.focus_set())
    
    # Password field
    pass_label_frame = tk.Frame(inner_frame, bg="#21262d")
    pass_label_frame.pack(fill=tk.X, pady=(0, 8))
    
    tk.Label(
        pass_label_frame,
        text="🔒 Password",
        font=("Segoe UI", 11, "bold"),
        bg="#21262d",
        fg="#58a6ff",
        anchor="w"
    ).pack(side=tk.LEFT)
    
    entry_new_pass = tk.Entry(
        inner_frame,
        font=("Segoe UI", 12),
        width=35,
        show="*",
        relief=tk.FLAT,
        bd=2,
        bg="#0d1117",
        fg="#ffffff",
        insertbackground="#58a6ff",
        highlightthickness=2,
        highlightbackground="#30363d",
        highlightcolor="#58a6ff"
    )
    entry_new_pass.pack(pady=(0, 20), ipady=8)
    entry_new_pass.bind('<FocusIn>', lambda e: entry_new_pass.config(highlightbackground="#58a6ff"))
    entry_new_pass.bind('<FocusOut>', lambda e: entry_new_pass.config(highlightbackground="#30363d"))
    entry_new_pass.bind('<Return>', lambda e: entry_confirm_pass.focus_set())
    
    # Confirm Password field
    confirm_label_frame = tk.Frame(inner_frame, bg="#21262d")
    confirm_label_frame.pack(fill=tk.X, pady=(0, 8))
    
    tk.Label(
        confirm_label_frame,
        text="🔐 Confirm Password",
        font=("Segoe UI", 11, "bold"),
        bg="#21262d",
        fg="#58a6ff",
        anchor="w"
    ).pack(side=tk.LEFT)
    
    entry_confirm_pass = tk.Entry(
        inner_frame,
        font=("Segoe UI", 12),
        width=35,
        show="*",
        relief=tk.FLAT,
        bd=2,
        bg="#0d1117",
        fg="#ffffff",
        insertbackground="#58a6ff",
        highlightthickness=2,
        highlightbackground="#30363d",
        highlightcolor="#58a6ff"
    )
    entry_confirm_pass.pack(pady=(0, 30), ipady=8)
    entry_confirm_pass.bind('<FocusIn>', lambda e: entry_confirm_pass.config(highlightbackground="#58a6ff"))
    entry_confirm_pass.bind('<FocusOut>', lambda e: entry_confirm_pass.config(highlightbackground="#30363d"))
    entry_confirm_pass.bind('<Return>', lambda e: create_account())
    
    # Status label
    status_label = tk.Label(
        inner_frame,
        text="",
        font=("Segoe UI", 9),
        bg="#21262d",
        fg="#f85149",
        wraplength=400,
        justify=tk.LEFT
    )
    status_label.pack(pady=(0, 15))
    
    def update_status(message, color="#f85149"):
        status_label.config(text=message, fg=color)
        create_window.update()
    
    def clear_status():
        status_label.config(text="")
    
    # Real-time validation
    def validate_username(*args):
        username = entry_new_user.get().strip()
        if username:
            if len(username) < 3:
                update_status("⚠️ Username must be at least 3 characters", "#f79000")
            else:
                clear_status()
    
    def validate_password(*args):
        password = entry_new_pass.get()
        if password:
            if len(password) < 4:
                update_status("⚠️ Password must be at least 4 characters", "#f79000")
            elif len(password) < 8:
                update_status("💡 Consider using a longer password for better security", "#58a6ff")
            else:
                clear_status()
    
    def validate_confirm(*args):
        password = entry_new_pass.get()
        confirm_pass = entry_confirm_pass.get()
        if confirm_pass:
            if password != confirm_pass:
                update_status("⚠️ Passwords do not match", "#f85149")
            else:
                update_status("✅ Passwords match!", "#238636")
    
    entry_new_user.bind('<KeyRelease>', validate_username)
    entry_new_pass.bind('<KeyRelease>', validate_password)
    entry_confirm_pass.bind('<KeyRelease>', validate_confirm)
    
    # Button container
    button_frame = tk.Frame(inner_frame, bg="#21262d")
    button_frame.pack(fill=tk.X, pady=(10, 0))
    
    def create_account():
        username = entry_new_user.get().strip()
        password = entry_new_pass.get()
        confirm_pass = entry_confirm_pass.get()
        
        clear_status()
        
        # Validation
        if not username or not password or not confirm_pass:
            update_status("❌ Please fill in all fields", "#f85149")
            return
        
        if len(username) < 3:
            update_status("❌ Username must be at least 3 characters", "#f85149")
            return
        
        if password != confirm_pass:
            update_status("❌ Passwords do not match", "#f85149")
            return
        
        if len(password) < 4:
            update_status("❌ Password must be at least 4 characters", "#f85149")
            return
        
        create_btn.config(state=tk.DISABLED, text="⏳ Creating Account...")
        create_window.update()
        
        if not conn or not cursor:
            update_status("❌ Database connection not available", "#f85149")
            create_btn.config(state=tk.NORMAL, text="✨ Create Account")
            return
        
        if not BCRYPT_AVAILABLE:
            update_status("❌ bcrypt module not available. Please install: pip install bcrypt", "#f85149")
            create_btn.config(state=tk.NORMAL, text="✨ Create Account")
            return
        
        try:
            # Check if username already exists
            cursor.execute("SELECT user_id FROM users WHERE username=?", (username,))
            if cursor.fetchone():
                update_status("❌ Username already exists. Please choose another.", "#f85149")
                create_btn.config(state=tk.NORMAL, text="✨ Create Account")
                return
            
            # Hash password with bcrypt
            hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
            
            # Create new user with hashed password
            cursor.execute(
                "INSERT INTO users (username, password, role, is_blocked) VALUES (?, ?, 'user', 0)",
                (username, hashed_password.decode('utf-8'))
            )
            conn.commit()
            
            update_status("✅ Account created successfully! Saving to database...", "#238636")
            create_window.update()
            create_window.after(500, lambda: [
                update_status("🎉 Account saved to database! You can now login.", "#238636"),
                create_window.after(1500, lambda: [create_window.destroy(), show_login_page()])
            ])
            
        except Exception as e:
            update_status(f"❌ Failed to create account: {str(e)}", "#f85149")
            create_btn.config(state=tk.NORMAL, text="✨ Create Account")
    
    # Create Account Button
    create_btn = tk.Button(
        button_frame,
        text="✨ Create Account",
        command=create_account,
        font=("Segoe UI", 13, "bold"),
        bg="#238636",
        fg="white",
        width=28,
        height=2,
        relief=tk.FLAT,
        cursor="hand2",
        activebackground="#2ea043",
        activeforeground="white",
        bd=0
    )
    create_btn.pack(pady=(0, 12))
    
    def on_create_enter(e):
        create_btn.config(bg="#2ea043")
    def on_create_leave(e):
        create_btn.config(bg="#238636")
    create_btn.bind("<Enter>", on_create_enter)
    create_btn.bind("<Leave>", on_create_leave)
    
    # Cancel button
    cancel_btn = tk.Button(
        button_frame,
        text="Cancel",
        command=create_window.destroy,
        font=("Segoe UI", 11),
        bg="#8b949e",
        fg="white",
        width=20,
        height=1,
        relief=tk.FLAT,
        cursor="hand2",
        activebackground="#6e7681",
        activeforeground="white",
        bd=0
    )
    cancel_btn.pack()
    
    def on_cancel_enter(e):
        cancel_btn.config(bg="#6e7681")
    def on_cancel_leave(e):
        cancel_btn.config(bg="#8b949e")
    cancel_btn.bind("<Enter>", on_cancel_enter)
    cancel_btn.bind("<Leave>", on_cancel_leave)
    
    entry_new_user.focus_set()

def show_access_request_panel():
    """Show access reason request panel for normal users"""
    clear_window()
    
    # Main container
    container = tk.Frame(root, bg="#0d1117")
    container.pack(fill=tk.BOTH, expand=True)
    
    # Header
    header_frame = tk.Frame(container, bg="#161b22", height=100)
    header_frame.pack(fill=tk.X)
    header_frame.pack_propagate(False)
    
    tk.Label(
        header_frame,
        text="🔐",
        font=("Arial", 40),
        bg="#161b22",
        fg="#58a6ff"
    ).pack(pady=(10, 0))
    
    tk.Label(
        header_frame,
        text="Access Request Required",
        font=("Segoe UI", 22, "bold"),
        bg="#161b22",
        fg="#ffffff"
    ).pack()
    
    tk.Label(
        header_frame,
        text=f"Welcome, {current_username}",
        font=("Segoe UI", 11),
        bg="#161b22",
        fg="#8b949e"
    ).pack(pady=(5, 0))
    
    # Main content
    content_frame = tk.Frame(container, bg="#21262d")
    content_frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER, relwidth=0.6, relheight=0.6)
    
    tk.Label(
        content_frame,
        text="Please provide a reason for accessing the system:",
        font=("Segoe UI", 12),
        bg="#21262d",
        fg="#ffffff",
        anchor="w"
    ).pack(fill=tk.X, padx=30, pady=(30, 10))
    
    # Reason text area
    reason_text = scrolledtext.ScrolledText(
        content_frame,
        width=60,
        height=8,
        font=("Segoe UI", 11),
        wrap=tk.WORD,
        relief=tk.FLAT,
        bg="#0d1117",
        fg="#ffffff",
        insertbackground="#58a6ff",
        highlightthickness=2,
        highlightbackground="#30363d",
        highlightcolor="#58a6ff"
    )
    reason_text.pack(fill=tk.BOTH, expand=True, padx=30, pady=10)
    reason_text.focus_set()
    
    # Button frame
    button_frame = tk.Frame(content_frame, bg="#21262d")
    button_frame.pack(fill=tk.X, padx=30, pady=(10, 30))
    
    def submit_request():
        reason = reason_text.get("1.0", tk.END).strip()
        
        if not reason:
            messagebox.showwarning("Warning", "Please provide a reason for access")
            return
        
        try:
            # Check if user already has a pending request
            cursor.execute("""
                SELECT req_id FROM access_requests 
                WHERE user_id = ? AND status = 'pending'
            """, (current_user_id,))
            
            if cursor.fetchone():
                messagebox.showinfo("Info", "You already have a pending access request. Please wait for admin approval.")
                return
            
            # Create access request
            cursor.execute("""
                INSERT INTO access_requests (user_id, reason, req_time, status)
                VALUES (?, ?, GETDATE(), 'pending')
            """, (current_user_id, reason))
            conn.commit()
            
            # Log event
            cursor.execute(
                "INSERT INTO events(user_id, system_id, event_type, event_time, status) VALUES (?, 1, 'access_request', GETDATE(), 'success')",
                (current_user_id,)
            )
            conn.commit()
            
            messagebox.showinfo("Success", "Access request submitted successfully! Waiting for admin approval.")
            show_user_dashboard()
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to submit request: {str(e)}")
    
    submit_btn = tk.Button(
        button_frame,
        text="📤 Submit Request",
        command=submit_request,
        font=("Segoe UI", 12, "bold"),
        bg="#238636",
        fg="white",
        width=20,
        height=2,
        relief=tk.FLAT,
        cursor="hand2",
        activebackground="#2ea043",
        activeforeground="white",
        bd=0
    )
    submit_btn.pack(side=tk.LEFT, padx=5)
    
    logout_btn = tk.Button(
        button_frame,
        text="🚪 Logout",
        command=logout,
        font=("Segoe UI", 12, "bold"),
        bg="#da3633",
        fg="white",
        width=15,
        height=2,
        relief=tk.FLAT,
        cursor="hand2",
        activebackground="#f85149",
        activeforeground="white",
        bd=0
    )
    logout_btn.pack(side=tk.RIGHT, padx=5)

def show_user_dashboard():
    """Show dashboard for normal users (no alerts, no security table)"""
    clear_window()

    top_bar = tk.Frame(root, bg=THEME["header"], height=70)
    top_bar.pack(fill=tk.X)
    top_bar.pack_propagate(False)

    tk.Label(
        top_bar,
        text=f"Welcome, {current_username} (User)",
        font=("Segoe UI", 16, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=20)

    tk.Button(
        top_bar,
        text="🚪 Logout",
        command=logout,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["danger"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=15,
        pady=8
    ).pack(side=tk.RIGHT, padx=20, pady=20)

    main_container = tk.Frame(root, bg=THEME["bg"])
    main_container.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

    status_frame = tk.Frame(main_container, bg=THEME["surface"], relief=tk.FLAT, bd=0)
    status_frame.pack(fill=tk.X, pady=(0, 20))

    tk.Label(
        status_frame,
        text="📊 Access Status",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["surface"],
        fg=THEME["accent"]
    ).pack(anchor="w", padx=20, pady=15)
    
    # Check access request status
    cursor.execute("""
        SELECT status, req_time FROM access_requests 
        WHERE user_id = ? 
        ORDER BY req_time DESC
    """, (current_user_id,))
    
    request = cursor.fetchone()
    
    status_text_frame = tk.Frame(status_frame, bg=THEME["surface"])
    status_text_frame.pack(fill=tk.X, padx=20, pady=(0, 15))

    if request:
        status = request[0]
        req_time = request[1]

        if status == 'pending':
            status_label = tk.Label(
                status_text_frame,
                text=f"⏳ Your access request is pending approval\nRequested on: {req_time}",
                font=("Segoe UI", 11),
                bg=THEME["surface"],
                fg=THEME["warning"],
                justify=tk.LEFT
            )
        elif status == 'approved':
            status_label = tk.Label(
                status_text_frame,
                text=f"✅ Your access request has been approved\nApproved on: {req_time}",
                font=("Segoe UI", 11),
                bg=THEME["surface"],
                fg=THEME["success"],
                justify=tk.LEFT
            )
        else:
            status_label = tk.Label(
                status_text_frame,
                text=f"❌ Your access request was rejected\nRejected on: {req_time}",
                font=("Segoe UI", 11),
                bg=THEME["surface"],
                fg=THEME["danger"],
                justify=tk.LEFT
            )
    else:
        status_label = tk.Label(
            status_text_frame,
            text="⚠️ No access request found. Please submit an access request.",
            font=("Segoe UI", 11),
            bg=THEME["surface"],
            fg=THEME["warning"],
            justify=tk.LEFT
        )

    status_label.pack(anchor="w")

    request_btn = tk.Button(
        status_frame,
        text="📝 Request Access",
        command=show_access_request_panel,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["primary"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=20,
        pady=10
    )
    request_btn.pack(side=tk.RIGHT, padx=20, pady=15)

    info_frame = tk.Frame(main_container, bg=THEME["surface"], relief=tk.FLAT, bd=0)
    info_frame.pack(fill=tk.BOTH, expand=True)

    tk.Label(
        info_frame,
        text="ℹ️ System Information",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["surface"],
        fg=THEME["accent"]
    ).pack(anchor="w", padx=20, pady=15)

    info_text = tk.Label(
        info_frame,
        text="You are logged in as a standard user.\nAccess to security alerts and monitoring features requires admin approval.\nPlease submit an access request if you need elevated privileges.",
        font=("Segoe UI", 11),
        bg=THEME["surface"],
        fg=THEME["muted"],
        justify=tk.LEFT
    )
    info_text.pack(anchor="w", padx=20, pady=(0, 20))


def show_approved_user_security_view():
    """Show Security Alerts + Security Events for users with approved access (read-only)."""
    clear_window()

    # Top bar
    top_bar = tk.Frame(root, bg=THEME["header"], height=70)
    top_bar.pack(fill=tk.X)
    top_bar.pack_propagate(False)

    tk.Label(
        top_bar,
        text=f"🛡️ Welcome, {current_username} (Security Access)",
        font=("Segoe UI", 16, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=20)

    tk.Button(
        top_bar,
        text="🚪 Logout",
        command=logout,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["danger"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=15,
        pady=8,
        activebackground=THEME["danger_hover"]
    ).pack(side=tk.RIGHT, padx=20, pady=20)

    main_container = tk.Frame(root, bg=THEME["bg"])
    main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    notebook = ttk.Notebook(main_container)
    notebook.pack(fill=tk.BOTH, expand=True)

    # Tab 1: Security Alerts (read-only)
    alerts_frame = tk.Frame(notebook, bg=THEME["bg"])
    notebook.add(alerts_frame, text="🔔 Security Alerts")

    alerts_header = tk.Frame(alerts_frame, bg=THEME["header"], height=50)
    alerts_header.pack(fill=tk.X)
    alerts_header.pack_propagate(False)

    tk.Label(
        alerts_header,
        text="Security Alerts & Notifications",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=15)

    tk.Button(
        alerts_header,
        text="🔄 Refresh",
        command=lambda: load_alerts(),
        font=("Segoe UI", 10),
        bg=THEME["success"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
        pady=5
    ).pack(side=tk.RIGHT, padx=20, pady=10)

    global alert_box
    alert_box = scrolledtext.ScrolledText(
        alerts_frame,
        width=80,
        height=30,
        font=("Consolas", 10),
        wrap=tk.WORD,
        relief=tk.FLAT,
        bg=THEME["bg"],
        fg=THEME["accent"],
        insertbackground=THEME["accent"]
    )
    alert_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    # Tab 2: Security Events (read-only)
    events_frame = tk.Frame(notebook, bg=THEME["bg"])
    notebook.add(events_frame, text="📊 Security Events")

    events_header = tk.Frame(events_frame, bg=THEME["header"], height=50)
    events_header.pack(fill=tk.X)
    events_header.pack_propagate(False)

    tk.Label(
        events_header,
        text="Security Events Log",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=15)

    tk.Button(
        events_header,
        text="🔄 Refresh",
        command=lambda: load_security_table(),
        font=("Segoe UI", 10),
        bg=THEME["success"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
        pady=5
    ).pack(side=tk.RIGHT, padx=20, pady=10)

    events_tree_frame = tk.Frame(events_frame, bg=THEME["bg"])
    events_tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    events_scroll_y = tk.Scrollbar(events_tree_frame, orient=tk.VERTICAL)
    events_scroll_x = tk.Scrollbar(events_tree_frame, orient=tk.HORIZONTAL)
    events_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
    events_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)

    global security_tree
    security_tree = ttk.Treeview(
        events_tree_frame,
        columns=("ID", "Username", "Event Type", "Time", "Status"),
        show="headings",
        style="Dark.Treeview",
        yscrollcommand=events_scroll_y.set,
        xscrollcommand=events_scroll_x.set
    )
    security_tree.heading("ID", text="ID")
    security_tree.heading("Username", text="Username")
    security_tree.heading("Event Type", text="Event Type")
    security_tree.heading("Time", text="Time")
    security_tree.heading("Status", text="Status")
    security_tree.column("ID", width=50)
    security_tree.column("Username", width=120)
    security_tree.column("Event Type", width=150)
    security_tree.column("Time", width=180)
    security_tree.column("Status", width=100)
    security_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    events_scroll_y.config(command=security_tree.yview)
    events_scroll_x.config(command=security_tree.xview)

    load_alerts()
    load_security_table()


def show_admin_dashboard():
    """Show admin security dashboard with SOC theme"""
    clear_window()

    top_bar = tk.Frame(root, bg=THEME["header"], height=70)
    top_bar.pack(fill=tk.X)
    top_bar.pack_propagate(False)

    tk.Label(
        top_bar,
        text=f"🛡️ Welcome, {current_username} (Admin)",
        font=("Segoe UI", 16, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=20)

    tk.Button(
        top_bar,
        text="🚪 Logout",
        command=logout,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["danger"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=15,
        pady=8,
        activebackground=THEME["danger_hover"]
    ).pack(side=tk.RIGHT, padx=20, pady=20)

    main_container = tk.Frame(root, bg=THEME["bg"])
    main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    notebook = ttk.Notebook(main_container)
    notebook.pack(fill=tk.BOTH, expand=True)

    access_frame = tk.Frame(notebook, bg=THEME["bg"])
    notebook.add(access_frame, text="📋 Access Requests")

    access_header = tk.Frame(access_frame, bg=THEME["header"], height=50)
    access_header.pack(fill=tk.X)
    access_header.pack_propagate(False)

    tk.Label(
        access_header,
        text="Pending Access Requests",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=15)
    
    refresh_access_btn = tk.Button(
        access_header,
        text="🔄 Refresh",
        command=lambda: load_access_requests(),
        font=("Segoe UI", 10),
        bg=THEME["success"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
        pady=5
    )
    refresh_access_btn.pack(side=tk.RIGHT, padx=20, pady=10)

    access_tree_frame = tk.Frame(access_frame, bg=THEME["bg"])
    access_tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    
    access_scroll_y = tk.Scrollbar(access_tree_frame, orient=tk.VERTICAL)
    access_scroll_x = tk.Scrollbar(access_tree_frame, orient=tk.HORIZONTAL)
    access_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
    access_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
    
    global access_tree
    access_tree = ttk.Treeview(
        access_tree_frame,
        columns=("ID", "Username", "Reason", "Time", "Status"),
        show="headings",
        style="Dark.Treeview",
        yscrollcommand=access_scroll_y.set,
        xscrollcommand=access_scroll_x.set
    )
    
    access_tree.heading("ID", text="ID")
    access_tree.heading("Username", text="Username")
    access_tree.heading("Reason", text="Reason")
    access_tree.heading("Time", text="Request Time")
    access_tree.heading("Status", text="Status")
    
    access_tree.column("ID", width=50)
    access_tree.column("Username", width=120)
    access_tree.column("Reason", width=300)
    access_tree.column("Time", width=150)
    access_tree.column("Status", width=100)
    
    access_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    access_scroll_y.config(command=access_tree.yview)
    access_scroll_x.config(command=access_tree.xview)
    
    access_action_frame = tk.Frame(access_frame, bg=THEME["bg"])
    access_action_frame.pack(fill=tk.X, padx=10, pady=10)
    
    def approve_request():
        selection = access_tree.selection()
        if not selection:
            messagebox.showwarning("Warning", "Please select a request to approve")
            return
        
        item = access_tree.item(selection[0])
        raw = item['values'][0]
        try:
            req_id = int(raw)
        except (ValueError, TypeError):
            m = re.search(r'\d+', str(raw))
            req_id = int(m.group()) if m else None
        if req_id is None:
            messagebox.showerror("Error", "Could not get request ID from selection")
            return

        try:
            cursor.execute("UPDATE access_requests SET status = 'approved' WHERE req_id = ?", (req_id,))
            conn.commit()
            
            # Log event
            cursor.execute("""
                INSERT INTO events(user_id, system_id, event_type, event_time, status)
                SELECT user_id, 1, 'access_approved', GETDATE(), 'success'
                FROM access_requests WHERE req_id = ?
            """, (req_id,))
            conn.commit()
            
            messagebox.showinfo("Success", "Access request approved")
            load_access_requests()
            load_security_table()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to approve request: {str(e)}")
    
    def reject_request():
        selection = access_tree.selection()
        if not selection:
            messagebox.showwarning("Warning", "Please select a request to reject")
            return
        
        item = access_tree.item(selection[0])
        raw = item['values'][0]
        try:
            req_id = int(raw)
        except (ValueError, TypeError):
            m = re.search(r'\d+', str(raw))
            req_id = int(m.group()) if m else None
        if req_id is None:
            messagebox.showerror("Error", "Could not get request ID from selection")
            return

        try:
            cursor.execute("UPDATE access_requests SET status = 'rejected' WHERE req_id = ?", (req_id,))
            conn.commit()
            
            # Log event
            cursor.execute("""
                INSERT INTO events(user_id, system_id, event_type, event_time, status)
                SELECT user_id, 1, 'access_rejected', GETDATE(), 'success'
                FROM access_requests WHERE req_id = ?
            """, (req_id,))
            conn.commit()
            
            messagebox.showinfo("Success", "Access request rejected")
            load_access_requests()
            load_security_table()

        except Exception as e:
            messagebox.showerror("Error", f"Failed to reject request: {str(e)}")
    
    approve_btn = tk.Button(
        access_action_frame,
        text="✅ Approve",
        command=approve_request,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["success"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=20,
        pady=8
    )
    approve_btn.pack(side=tk.LEFT, padx=5)

    reject_btn = tk.Button(
        access_action_frame,
        text="❌ Reject",
        command=reject_request,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["danger"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=20,
        pady=8
    )
    reject_btn.pack(side=tk.LEFT, padx=5)

    alerts_frame = tk.Frame(notebook, bg=THEME["bg"])
    notebook.add(alerts_frame, text="🔔 Security Alerts")

    alerts_header = tk.Frame(alerts_frame, bg=THEME["header"], height=50)
    alerts_header.pack(fill=tk.X)
    alerts_header.pack_propagate(False)

    tk.Label(
        alerts_header,
        text="Security Alerts & Notifications",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=15)

    refresh_alerts_btn = tk.Button(
        alerts_header,
        text="🔄 Refresh",
        command=lambda: load_alerts(),
        font=("Segoe UI", 10),
        bg=THEME["success"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
        pady=5
    )
    refresh_alerts_btn.pack(side=tk.RIGHT, padx=20, pady=10)

    global alert_box
    alert_box = scrolledtext.ScrolledText(
        alerts_frame,
        width=80,
        height=30,
        font=("Consolas", 10),
        wrap=tk.WORD,
        relief=tk.FLAT,
        bg=THEME["bg"],
        fg=THEME["accent"],
        insertbackground=THEME["accent"]
    )
    alert_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    events_frame = tk.Frame(notebook, bg=THEME["bg"])
    notebook.add(events_frame, text="📊 Security Events")

    events_header = tk.Frame(events_frame, bg=THEME["header"], height=50)
    events_header.pack(fill=tk.X)
    events_header.pack_propagate(False)

    tk.Label(
        events_header,
        text="Security Events Log",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=15)

    refresh_events_btn = tk.Button(
        events_header,
        text="🔄 Refresh",
        command=lambda: load_security_table(),
        font=("Segoe UI", 10),
        bg=THEME["success"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
        pady=5
    )
    refresh_events_btn.pack(side=tk.RIGHT, padx=20, pady=10)

    events_tree_frame = tk.Frame(events_frame, bg=THEME["bg"])
    events_tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    
    events_scroll_y = tk.Scrollbar(events_tree_frame, orient=tk.VERTICAL)
    events_scroll_x = tk.Scrollbar(events_tree_frame, orient=tk.HORIZONTAL)
    events_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
    events_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
    
    global security_tree
    security_tree = ttk.Treeview(
        events_tree_frame,
        columns=("ID", "Username", "Event Type", "Time", "Status"),
        show="headings",
        style="Dark.Treeview",
        yscrollcommand=events_scroll_y.set,
        xscrollcommand=events_scroll_x.set
    )
    
    security_tree.heading("ID", text="ID")
    security_tree.heading("Username", text="Username")
    security_tree.heading("Event Type", text="Event Type")
    security_tree.heading("Time", text="Time")
    security_tree.heading("Status", text="Status")
    
    security_tree.column("ID", width=50)
    security_tree.column("Username", width=120)
    security_tree.column("Event Type", width=150)
    security_tree.column("Time", width=180)
    security_tree.column("Status", width=100)
    
    security_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    events_scroll_y.config(command=security_tree.yview)
    events_scroll_x.config(command=security_tree.xview)
    
    account_frame = tk.Frame(notebook, bg=THEME["bg"])
    notebook.add(account_frame, text="👥 Account Management")

    account_header = tk.Frame(account_frame, bg=THEME["header"], height=50)
    account_header.pack(fill=tk.X)
    account_header.pack_propagate(False)

    tk.Label(
        account_header,
        text="User Account Management",
        font=("Segoe UI", 14, "bold"),
        bg=THEME["header"],
        fg=THEME["text"]
    ).pack(side=tk.LEFT, padx=20, pady=15)

    account_buttons_frame = tk.Frame(account_frame, bg=THEME["bg"])
    account_buttons_frame.pack(fill=tk.X, padx=20, pady=20)

    tk.Button(
        account_buttons_frame,
        text="➕ Create Account",
        command=show_create_account,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["success"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=20,
        pady=10
    ).pack(side=tk.LEFT, padx=5)

    tk.Button(
        account_buttons_frame,
        text="🗑️ Delete Account",
        command=show_delete_account,
        font=("Segoe UI", 11, "bold"),
        bg=THEME["danger"],
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=20,
        pady=10
    ).pack(side=tk.LEFT, padx=5)
    
    # Load initial data
    load_access_requests()
    load_alerts()
    load_security_table()

def load_access_requests():
    """Load access requests for admin"""
    try:
        cursor.execute("""
            SELECT ar.req_id, u.username, ar.reason, ar.req_time, ar.status
            FROM access_requests ar
            JOIN users u ON ar.user_id = u.user_id
            ORDER BY ar.req_time DESC
        """)
        
        rows = cursor.fetchall()
        
        # Clear existing items
        for item in access_tree.get_children():
            access_tree.delete(item)
        
        # Insert data (ensure tuple of scalars so req_id is int, not string repr)
        for r in rows:
            req_id = r[0]
            if hasattr(req_id, '__iter__') and not isinstance(req_id, str):
                req_id = req_id[0] if req_id else 0
            row = (int(req_id),) + tuple(str(x) if x is not None else '' for x in r[1:])
            access_tree.insert("", tk.END, values=row)
    except Exception as e:
        messagebox.showerror("Error", f"Failed to load access requests: {str(e)}")

def load_alerts():
    """Load security alerts (admin only)"""
    try:
        cursor.execute("""
            SELECT u.username, a.alert_message, a.alert_time
            FROM alerts a
            JOIN users u ON a.user_id = u.user_id
            ORDER BY a.alert_time DESC
        """)
        
        rows = cursor.fetchall()
        
        alert_box.delete("1.0", tk.END)
        
        if not rows:
            alert_box.insert(tk.END, "No alerts found.\n")
        else:
            for r in rows:
                alert_box.insert(tk.END, f"👤 User: {r[0]}\n", "header")
                alert_box.insert(tk.END, f"⚠️ Alert: {r[1]}\n", "alert")
                alert_box.insert(tk.END, f"🕐 Time: {r[2]}\n", "time")
                alert_box.insert(tk.END, "─" * 70 + "\n\n", "divider")
        
        # Configure tags for styling (THEME colors)
        alert_box.tag_config("header", foreground=THEME["accent"], font=("Consolas", 10, "bold"))
        alert_box.tag_config("alert", foreground=THEME["warning"], font=("Consolas", 10))
        alert_box.tag_config("time", foreground=THEME["muted"], font=("Consolas", 9))
        alert_box.tag_config("divider", foreground=THEME["border"])
    except Exception as e:
        messagebox.showerror("Error", f"Failed to load alerts: {str(e)}")

def load_security_table():
    """Load security events table (admin only)"""
    try:
        cursor.execute("""
            SELECT 
                e.event_id,
                u.username,
                e.event_type,
                e.event_time,
                e.status
            FROM events e
            JOIN users u ON e.user_id = u.user_id
            ORDER BY e.event_time DESC
        """)
        
        rows = cursor.fetchall()
        
        # Clear existing items
        for item in security_tree.get_children():
            security_tree.delete(item)
        
        # Insert data
        for r in rows:
            security_tree.insert("", tk.END, values=r)
    except Exception as e:
        messagebox.showerror("Error", f"Failed to load security table: {str(e)}")

def show_delete_account():
    """Show delete account window"""
    delete_window = tk.Toplevel(root)
    delete_window.title("Delete Account")
    delete_window.geometry("500x400")
    delete_window.configure(bg="#0d1117")
    delete_window.transient(root)
    delete_window.grab_set()
    
    # Center the window
    delete_window.update_idletasks()
    x = (delete_window.winfo_screenwidth() // 2) - (500 // 2)
    y = (delete_window.winfo_screenheight() // 2) - (400 // 2)
    delete_window.geometry(f"500x400+{x}+{y}")
    
    # Container
    container = tk.Frame(delete_window, bg="#0d1117")
    container.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
    
    # Title
    tk.Label(
        container,
        text="🗑️ Delete Account",
        font=("Segoe UI", 18, "bold"),
        bg="#0d1117",
        fg="#f85149"
    ).pack(pady=(0, 15))
    
    # List of users
    tk.Label(
        container,
        text="Select user to delete:",
        font=("Segoe UI", 11),
        bg="#0d1117",
        fg="#ffffff"
    ).pack(anchor="w", pady=(0, 10))
    
    # Get all users except current admin
    cursor.execute("SELECT username FROM users WHERE username != ? ORDER BY username", (current_username,))
    users = cursor.fetchall()
    
    if not users:
        tk.Label(
            container,
            text="No other users found",
            font=("Segoe UI", 10),
            bg="#0d1117",
            fg="#8b949e"
        ).pack(pady=20)
        tk.Button(
            container,
            text="Close",
            command=delete_window.destroy,
            font=("Segoe UI", 10),
            bg="#8b949e",
            fg="white",
            width=15,
            relief=tk.FLAT
        ).pack(pady=20)
        return
    
    # Listbox with scrollbar
    list_frame = tk.Frame(container, bg="#0d1117")
    list_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))
    
    scrollbar = tk.Scrollbar(list_frame)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    user_listbox = tk.Listbox(
        list_frame,
        font=("Segoe UI", 11),
        yscrollcommand=scrollbar.set,
        selectmode=tk.SINGLE,
        height=10,
        bg="#21262d",
        fg="#ffffff",
        selectbackground="#58a6ff"
    )
    user_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.config(command=user_listbox.yview)
    
    for user in users:
        user_listbox.insert(tk.END, user[0])
    
    def delete_selected():
        selection = user_listbox.curselection()
        if not selection:
            messagebox.showwarning("Warning", "Please select a user to delete")
            return
        
        username_to_delete = user_listbox.get(selection[0])
        
        # Confirm deletion
        if not messagebox.askyesno(
            "Confirm Delete",
            f"Are you sure you want to delete user '{username_to_delete}'?\n\nThis action cannot be undone!"
        ):
            return
        
        try:
            # Get user_id
            cursor.execute("SELECT user_id FROM users WHERE username=?", (username_to_delete,))
            user_row = cursor.fetchone()
            
            if not user_row:
                messagebox.showerror("Error", "User not found")
                return
            
            user_id = user_row[0]
            
            # Delete user
            cursor.execute("DELETE FROM users WHERE user_id=?", (user_id,))
            conn.commit()
            
            messagebox.showinfo("Success", f"User '{username_to_delete}' deleted successfully")
            delete_window.destroy()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to delete user: {str(e)}")
    
    # Delete button
    tk.Button(
        container,
        text="Delete Selected User",
        command=delete_selected,
        font=("Segoe UI", 11, "bold"),
        bg="#da3633",
        fg="white",
        width=20,
        height=2,
        relief=tk.FLAT,
        cursor="hand2"
    ).pack(pady=(10, 5))
    
    # Cancel button
    tk.Button(
        container,
        text="Cancel",
        command=delete_window.destroy,
        font=("Segoe UI", 10),
        bg="#8b949e",
        fg="white",
        width=15,
        relief=tk.FLAT,
        cursor="hand2"
    ).pack()

def login():
    """Handle login with bcrypt password verification"""
    global current_user_id, current_username, current_user_role, is_blocked
    
    if not conn or not cursor:
        messagebox.showerror("Database Error", "Database connection not available.")
        return
    
    user = entry_user.get().strip()
    pwd = entry_pass.get()
    
    if not user or not pwd:
        messagebox.showerror("Error", "Please enter username and password")
        return
    
    try:
        cursor.execute("SELECT user_id, password, is_blocked, role FROM users WHERE username=?", (user,))
        u = cursor.fetchone()
        
        if not u:
            messagebox.showerror("Login", "User not found")
            return
        
        user_id, stored_password, blocked, role = u
        
        # FORCE admin role (safety)
        if user.lower() == "admin":
            role = "admin"
        
        if blocked == 1:
            messagebox.showerror("Blocked", "User is blocked due to security violation")
            return
        
        password_valid = False
        
        if stored_password and stored_password.startswith('$2b$'):
            if not BCRYPT_AVAILABLE:
                messagebox.showerror("Error", "bcrypt not installed")
                return
            password_valid = bcrypt.checkpw(pwd.encode('utf-8'), stored_password.encode('utf-8'))
        else:
            password_valid = (stored_password == pwd)
            if password_valid and BCRYPT_AVAILABLE:
                hashed = bcrypt.hashpw(pwd.encode('utf-8'), bcrypt.gensalt())
                cursor.execute("UPDATE users SET password=? WHERE user_id=?", (hashed.decode(), user_id))
                conn.commit()
        
        if password_valid:
            current_user_id = user_id
            current_username = user
            current_user_role = role
            
            cursor.execute(
                "INSERT INTO events(user_id, system_id, event_type, event_time, status) VALUES (?,1,'login',GETDATE(),'success')",
                (user_id,)
            )
            conn.commit()
            
            # ROUTING FIX
            if role == "admin":
                show_admin_dashboard()
            else:
                cursor.execute("""
                    SELECT status FROM access_requests
                    WHERE user_id=? AND status='approved'
                """, (user_id,))
                
                if cursor.fetchone():
                    show_approved_user_security_view()
                else:
                    show_access_request_panel()
        
        else:
            cursor.execute(
                "INSERT INTO events(user_id, system_id, event_type, event_time, status) VALUES (?,1,'login',GETDATE(),'failed')",
                (user_id,)
            )
            conn.commit()
            messagebox.showerror("Login", "Invalid password")
            
    except Exception as e:
        messagebox.showerror("Error", f"Login failed: {str(e)}")

def logout():
    """Handle logout"""
    global current_user_id, current_username, current_user_role, is_blocked
    
    if current_user_id and conn and cursor:
        try:
            cursor.execute(
                "INSERT INTO events(user_id, system_id, event_type, event_time, status) VALUES (?, 1, 'logout', GETDATE(), 'success')",
                (current_user_id,)
            )
            conn.commit()
        except Exception as e:
            print(f"Logout event logging warning: {e}")
    
    current_user_id = None
    current_username = None
    current_user_role = None
    is_blocked = False
    show_login_page()

def clear_window():
    """Clear all widgets from root window"""
    for widget in root.winfo_children():
        widget.destroy()

# Main window initialization
root = tk.Tk()
root.title("Security Operations Center - Database-Centric Security Event Monitoring System")
root.geometry("1400x800")
root.configure(bg=THEME["bg"])

# Apply global modern styling (fonts + ttk theme)
setup_modern_ui()

# Initialize database connection
if init_database_connection():
    # Initialize database schema
    init_database()
    # Show login page
    show_login_page()
else:
    # Show error message but still show the window
    error_frame = tk.Frame(root, bg="#0d1117")
    error_frame.pack(fill=tk.BOTH, expand=True)
    
    tk.Label(
        error_frame,
        text="⚠️ Database Connection Failed",
        font=("Segoe UI", 20, "bold"),
        bg="#0d1117",
        fg="#f85149"
    ).pack(pady=50)
    
    tk.Label(
        error_frame,
        text="Please check:\n1. SQL Server is running\n2. Database 'SecurityMonitoring' exists\n3. Server name is correct (PRASHANT\\SQLEXPRESS)\n4. Windows Authentication is enabled",
        font=("Segoe UI", 12),
        bg="#0d1117",
        fg="#8b949e",
        justify=tk.LEFT
    ).pack(pady=20)
    
    def retry_connection():
        if init_database_connection():
            if init_database():
                error_frame.destroy()
                show_login_page()
            else:
                messagebox.showerror("Error", "Database initialization failed")
        else:
            messagebox.showerror("Error", "Database connection failed. Please check your settings.")
    
    tk.Button(
        error_frame,
        text="🔄 Retry Connection",
        command=retry_connection,
        font=("Segoe UI", 12, "bold"),
        bg="#238636",
        fg="white",
        relief=tk.FLAT,
        cursor="hand2",
        padx=20,
        pady=10
    ).pack(pady=20)

root.mainloop()

# Close connection on exit
if conn:
    try:
        conn.close()
    except:
        pass

