import pyodbc
import tkinter as tk
from tkinter import scrolledtext

def load_alerts():
    conn = pyodbc.connect(
        "Driver={SQL Server};"
        "Server=PRASHANT\\SQLEXPRESS;"
        "Database=SecurityMonitoring;"
        "Trusted_Connection=yes;"
    )

    cursor = conn.cursor()

    cursor.execute("""
    SELECT u.username,a.alert_message,a.alert_time
    FROM alerts a
    JOIN users u ON a.user_id=u.user_id
    """)

    rows = cursor.fetchall()

    text.delete("1.0", tk.END)

    for r in rows:
        text.insert(tk.END,f"User: {r[0]}\n")
        text.insert(tk.END,f"Alert: {r[1]}\n")
        text.insert(tk.END,f"Time: {r[2]}\n")
        text.insert(tk.END,"-------------------------\n")

    conn.close()

root = tk.Tk()
root.title("Security Monitoring Dashboard")
root.geometry("500x400")

btn = tk.Button(root,text="Load Security Alerts",command=load_alerts)
btn.pack(pady=10)

text = scrolledtext.ScrolledText(root,width=60,height=20)
text.pack()

root.mainloop()
