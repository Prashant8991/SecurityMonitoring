import pyodbc
import tkinter as tk
from tkinter import messagebox

conn = pyodbc.connect(
    "Driver={SQL Server};"
    "Server=PRASHANT\\SQLEXPRESS;"
    "Database=SecurityMonitoring;"
    "Trusted_Connection=yes;"
)

cursor = conn.cursor()

def login():
    user = entry_user.get()
    pwd = entry_pass.get()

    cursor.execute("SELECT user_id FROM users WHERE username=? AND password=?", (user, pwd))
    row = cursor.fetchone()

    if row:
        cursor.execute(
            "INSERT INTO events(user_id,system_id,event_type,event_time,status) VALUES (?,1,'login',GETDATE(),'success')",
            (row[0],)
        )
        conn.commit()
        messagebox.showinfo("Login", "Login Successful")

    else:
        cursor.execute("SELECT user_id FROM users WHERE username=?", (user,))
        u = cursor.fetchone()

        if u:
            cursor.execute(
                "INSERT INTO events(user_id,system_id,event_type,event_time,status) VALUES (?,1,'login',GETDATE(),'failed')",
                (u[0],)
            )
            conn.commit()
            messagebox.showwarning("Login", "Wrong Password")
        else:
            messagebox.showerror("Login", "User not found")

root = tk.Tk()
root.title("Login Simulator")
root.geometry("300x200")

tk.Label(root,text="Username").pack()
entry_user = tk.Entry(root)
entry_user.pack()

tk.Label(root,text="Password").pack()
entry_pass = tk.Entry(root, show="*")
entry_pass.pack()

tk.Button(root,text="Login",command=login).pack(pady=10)

root.mainloop()
