"""
Smart Fee Collection Engine — Dataset Loader
Converts Excel → SQLite database with normalized tables
"""

import pandas as pd
import sqlite3
import hashlib
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "fee_engine.db")
EXCEL_PATH = os.path.join(os.path.dirname(__file__), "data", "smart_fee_collection_final.xlsx")

def hash_password(raw):
    return hashlib.sha256(raw.encode()).hexdigest()

def load_excel_to_db(excel_path=EXCEL_PATH, db_path=DB_PATH):
    print(f"[Loader] Reading Excel: {excel_path}")
    df = pd.read_excel(excel_path, sheet_name="Student Data")

    # ── Normalize columns ──────────────────────────────────────────────────
    df.columns = [c.strip().upper().replace(" ", "_") for c in df.columns]

    # ── Fill missing values ────────────────────────────────────────────────
    df["SCHOLARSHIP_AMOUNT"] = df["SCHOLARSHIP_AMOUNT"].fillna(0)
    df["INSTALLMENT_AMOUNT"]  = df["INSTALLMENT_AMOUNT"].fillna(0)
    df["INSTALLMENT_COUNT"]   = df["INSTALLMENT_COUNT"].fillna(1)
    df["PARENT_PHONE"]        = df["PARENT_PHONE"].fillna("N/A")
    df["REMINDER_SENT"]       = df["REMINDER_SENT"].fillna("No")
    df["PAYMENT_METHOD"]      = df["PAYMENT_METHOD"].fillna("Cash")

    # ── Parse dates ────────────────────────────────────────────────────────
    df["DUE_DATE"]           = pd.to_datetime(df["DUE_DATE"], errors="coerce").dt.strftime("%Y-%m-%d")
    df["LAST_PAYMENT_DATE"]  = pd.to_datetime(df["LAST_PAYMENT_DATE"], errors="coerce").dt.strftime("%Y-%m-%d")

    conn = sqlite3.connect(db_path)
    c    = conn.cursor()

    # ── Schema ─────────────────────────────────────────────────────────────
    c.executescript("""
    PRAGMA foreign_keys = ON;

    CREATE TABLE IF NOT EXISTS students (
        student_id        TEXT PRIMARY KEY,
        name              TEXT NOT NULL,
        department        TEXT,
        year              INTEGER,
        email             TEXT UNIQUE,
        parent_phone      TEXT,
        password_hash     TEXT,
        scholarship       REAL DEFAULT 0,
        installment_plan  TEXT DEFAULT 'No',
        installment_count INTEGER DEFAULT 1,
        installment_amount REAL DEFAULT 0,
        payment_method    TEXT,
        created_at        TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS fee_records (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id       TEXT REFERENCES students(student_id),
        total_fee        REAL,
        paid_amount      REAL,
        pending_fee      REAL,
        due_date         TEXT,
        fee_status       TEXT,
        defaulter_status TEXT,
        last_payment_date TEXT,
        reminder_sent    TEXT DEFAULT 'No',
        updated_at       TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS payments (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id      TEXT REFERENCES students(student_id),
        amount          REAL,
        method          TEXT,
        txn_id          TEXT,
        status          TEXT DEFAULT 'Success',
        paid_at         TEXT DEFAULT CURRENT_TIMESTAMP,
        receipt_no      TEXT
    );

    CREATE TABLE IF NOT EXISTS emi_plans (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id      TEXT REFERENCES students(student_id),
        total_amount    REAL,
        installments    INTEGER,
        per_installment REAL,
        paid_count      INTEGER DEFAULT 0,
        status          TEXT DEFAULT 'Pending',
        created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
        approved_by     TEXT
    );

    CREATE TABLE IF NOT EXISTS reminders (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id  TEXT REFERENCES students(student_id),
        message     TEXT,
        sent_at     TEXT DEFAULT CURRENT_TIMESTAMP,
        channel     TEXT DEFAULT 'email',
        status      TEXT DEFAULT 'Sent'
    );

    CREATE TABLE IF NOT EXISTS admins (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        username      TEXT UNIQUE,
        password_hash TEXT,
        name          TEXT,
        created_at    TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # ── Seed admin ─────────────────────────────────────────────────────────
    c.execute("INSERT OR IGNORE INTO admins (username, password_hash, name) VALUES (?, ?, ?)",
              ("admin", hash_password("admin123"), "System Administrator"))

    # ── Insert students & fee records ──────────────────────────────────────
    inserted = 0
    for _, row in df.iterrows():
        sid = str(row["STUDENT_ID"]).strip()
        pwd = hash_password(sid)   # default password = student ID

        c.execute("""
            INSERT OR REPLACE INTO students
            (student_id, name, department, year, email, parent_phone,
             password_hash, scholarship, installment_plan,
             installment_count, installment_amount, payment_method)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            sid,
            str(row["STUDENT_NAME"]),
            str(row["DEPARTMENT"]),
            int(row["YEAR"]),
            str(row["EMAIL"]).strip(),
            str(row["PARENT_PHONE"]),
            pwd,
            float(row["SCHOLARSHIP_AMOUNT"]),
            str(row["INSTALLMENT_PLAN"]),
            int(row["INSTALLMENT_COUNT"]),
            float(row["INSTALLMENT_AMOUNT"]),
            str(row["PAYMENT_METHOD"]),
        ))

        c.execute("""
            INSERT OR REPLACE INTO fee_records
            (student_id, total_fee, paid_amount, pending_fee,
             due_date, fee_status, defaulter_status,
             last_payment_date, reminder_sent)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (
            sid,
            float(row["TOTAL_FEE"]),
            float(row["PAID_AMOUNT"]),
            float(row["PENDING_FEE"]),
            str(row["DUE_DATE"]),
            str(row["FEE_STATUS"]),
            str(row["DEFAULTER_STATUS"]),
            str(row["LAST_PAYMENT_DATE"]),
            str(row["REMINDER_SENT"]),
        ))

        # seed EMI plans for installment students
        if str(row["INSTALLMENT_PLAN"]).strip().lower() == "yes":
            c.execute("""
                INSERT OR IGNORE INTO emi_plans
                (student_id, total_amount, installments, per_installment, status)
                VALUES (?,?,?,?,?)
            """, (
                sid,
                float(row["TOTAL_FEE"]),
                int(row["INSTALLMENT_COUNT"]),
                float(row["INSTALLMENT_AMOUNT"]),
                "Approved" if str(row["FEE_STATUS"]) != "Overdue" else "Overdue",
            ))

        inserted += 1

    conn.commit()
    conn.close()
    print(f"[Loader] ✅ Loaded {inserted} student records into {db_path}")

if __name__ == "__main__":
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    import shutil
    src = "/mnt/user-data/uploads/smart_fee_collection_final.xlsx"
    if os.path.exists(src):
        shutil.copy(src, EXCEL_PATH)
    load_excel_to_db()
