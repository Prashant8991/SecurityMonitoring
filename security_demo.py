import pyodbc

conn = pyodbc.connect(
    "Driver={SQL Server};"
    "Server=PRASHANT\\SQLEXPRESS;"
    "Database=SecurityMonitoring;"
    "Trusted_Connection=yes;"
)

cursor = conn.cursor()

cursor.execute("SELECT user_id,alert_message,alert_time FROM alerts")

rows = cursor.fetchall()

print("\n===== SECURITY ALERTS =====\n")

for r in rows:
    print("User ID:",r[0])
    print("Alert:",r[1])
    print("Time:",r[2])
    print("----------------------")

conn.close()
