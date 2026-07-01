import psycopg2
try:
    conn = psycopg2.connect(host="127.0.0.1", port=5434, user="sie_user", password="sie_dev_password", dbname="sie")
    print("PostgreSQL OK on 5434")
    conn.close()
except Exception as e:
    print(f"FAILED: {e}")
