"""
Smart Fee Collection Engine — Flask Backend
All REST APIs for Student Panel + Admin Panel
"""

from flask import Flask, request, jsonify, session, render_template, send_file
import sqlite3, hashlib, os, uuid, json
from datetime import datetime, timedelta
from functools import wraps
import io

app = Flask(__name__)
app.secret_key = "SFCE_SECRET_2025_PROD"

BASE_DIR  = os.path.dirname(__file__)
DB_PATH   = os.path.join(BASE_DIR, "data", "fee_engine.db")

# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def hash_pw(raw):
    return hashlib.sha256(raw.encode()).hexdigest()

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "student_id" not in session:
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "admin_id" not in session:
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated

def fmt_inr(n):
    return f"₹{float(n):,.0f}"

# ─────────────────────────────────────────────────────────────
# Page Routes
# ─────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/student")
def student_page():
    return render_template("student.html")

@app.route("/admin")
def admin_page():
    return render_template("admin.html")

# ─────────────────────────────────────────────────────────────
# AUTH APIs
# ─────────────────────────────────────────────────────────────

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json()
    identity = data.get("identity", "").strip()
    password  = data.get("password", "").strip()
    role      = data.get("role", "student")

    db = get_db()

    if role == "admin":
        row = db.execute(
            "SELECT * FROM admins WHERE username=? AND password_hash=?",
            (identity, hash_pw(password))
        ).fetchone()
        if row:
            session["admin_id"] = row["id"]
            session["admin_name"] = row["name"]
            db.close()
            return jsonify({"success": True, "name": row["name"], "role": "admin"})
        db.close()
        return jsonify({"success": False, "error": "Invalid admin credentials"}), 401

    # Student login (by ID or email)
    row = db.execute(
        """SELECT s.*, f.total_fee, f.paid_amount, f.pending_fee,
                  f.due_date, f.fee_status, f.defaulter_status, f.last_payment_date
           FROM students s JOIN fee_records f ON s.student_id = f.student_id
           WHERE (s.student_id=? OR s.email=?) AND s.password_hash=?""",
        (identity, identity, hash_pw(password))
    ).fetchone()

    if row:
        session["student_id"] = row["student_id"]
        db.close()
        return jsonify({
            "success": True,
            "student_id": row["student_id"],
            "name": row["name"],
            "role": "student"
        })
    db.close()
    return jsonify({"success": False, "error": "Invalid credentials"}), 401


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})

# ─────────────────────────────────────────────────────────────
# STUDENT APIs
# ─────────────────────────────────────────────────────────────

@app.route("/api/student/dashboard")
@login_required
def student_dashboard():
    sid = session["student_id"]
    db  = get_db()
    row = db.execute("""
        SELECT s.*, f.total_fee, f.paid_amount, f.pending_fee,
               f.due_date, f.fee_status, f.defaulter_status,
               f.last_payment_date, f.reminder_sent
        FROM students s JOIN fee_records f ON s.student_id = f.student_id
        WHERE s.student_id=?
    """, (sid,)).fetchone()

    payments = db.execute(
        "SELECT * FROM payments WHERE student_id=? ORDER BY paid_at DESC",
        (sid,)
    ).fetchall()

    emi = db.execute(
        "SELECT * FROM emi_plans WHERE student_id=? ORDER BY created_at DESC LIMIT 1",
        (sid,)
    ).fetchone()

    reminders = db.execute(
        "SELECT * FROM reminders WHERE student_id=? ORDER BY sent_at DESC LIMIT 5",
        (sid,)
    ).fetchall()

    db.close()

    # Days until due
    try:
        due = datetime.strptime(row["due_date"], "%Y-%m-%d")
        days_left = (due - datetime.now()).days
    except:
        days_left = None

    return jsonify({
        "profile": {
            "student_id":  row["student_id"],
            "name":        row["name"],
            "department":  row["department"],
            "year":        row["year"],
            "email":       row["email"],
            "parent_phone": row["parent_phone"],
            "scholarship": row["scholarship"],
            "payment_method": row["payment_method"],
        },
        "fees": {
            "total":      row["total_fee"],
            "paid":       row["paid_amount"],
            "pending":    row["pending_fee"],
            "due_date":   row["due_date"],
            "fee_status": row["fee_status"],
            "defaulter":  row["defaulter_status"],
            "last_paid":  row["last_payment_date"],
            "days_left":  days_left,
        },
        "payments": [dict(p) for p in payments],
        "emi": dict(emi) if emi else None,
        "reminders": [dict(r) for r in reminders],
    })


@app.route("/api/student/payment", methods=["POST"])
@login_required
def make_payment():
    sid  = session["student_id"]
    data = request.get_json()
    amount  = float(data.get("amount", 0))
    method  = data.get("method", "UPI")

    if amount <= 0:
        return jsonify({"success": False, "error": "Invalid amount"}), 400

    db = get_db()
    fee = db.execute(
        "SELECT * FROM fee_records WHERE student_id=?", (sid,)
    ).fetchone()

    if fee["pending_fee"] <= 0:
        db.close()
        return jsonify({"success": False, "error": "No pending fees"}), 400

    amount = min(amount, fee["pending_fee"])   # cap at pending

    txn_id    = "TXN" + uuid.uuid4().hex[:10].upper()
    receipt_no = "RCT" + uuid.uuid4().hex[:8].upper()
    now       = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    db.execute("""
        INSERT INTO payments (student_id, amount, method, txn_id, status, paid_at, receipt_no)
        VALUES (?,?,?,?,'Success',?,?)
    """, (sid, amount, method, txn_id, now, receipt_no))

    new_paid    = fee["paid_amount"] + amount
    new_pending = max(0, fee["pending_fee"] - amount)
    status      = "Fully Paid" if new_pending == 0 else "Half Paid"
    defaulter   = "Paid" if new_pending == 0 else "Pending"

    db.execute("""
        UPDATE fee_records SET paid_amount=?, pending_fee=?,
        fee_status=?, defaulter_status=?, last_payment_date=?,
        updated_at=? WHERE student_id=?
    """, (new_paid, new_pending, status, defaulter, now[:10], now, sid))

    db.commit()
    db.close()

    return jsonify({
        "success":    True,
        "txn_id":     txn_id,
        "receipt_no": receipt_no,
        "amount":     amount,
        "message":    f"Payment of ₹{amount:,.0f} processed successfully!",
    })


@app.route("/api/student/history")
@login_required
def student_history():
    sid = session["student_id"]
    db  = get_db()
    payments = db.execute(
        "SELECT * FROM payments WHERE student_id=? ORDER BY paid_at DESC",
        (sid,)
    ).fetchall()
    db.close()
    return jsonify([dict(p) for p in payments])


@app.route("/api/student/receipt/<receipt_no>")
@login_required
def download_receipt(receipt_no):
    sid = session["student_id"]
    db  = get_db()
    p   = db.execute(
        "SELECT p.*, s.name, s.department, s.year, s.email FROM payments p "
        "JOIN students s ON p.student_id=s.student_id "
        "WHERE p.receipt_no=? AND p.student_id=?", (receipt_no, sid)
    ).fetchone()
    db.close()

    if not p:
        return jsonify({"error": "Receipt not found"}), 404

    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8">
<title>Fee Receipt {receipt_no}</title>
<style>
  body{{font-family:Arial,sans-serif;margin:40px;background:#f9f9f9}}
  .receipt{{background:#fff;padding:40px;border:2px solid #1a237e;border-radius:8px;max-width:600px;margin:auto}}
  h2{{color:#1a237e;text-align:center}}
  .logo{{text-align:center;font-size:24px;font-weight:bold;color:#1a237e;margin-bottom:4px}}
  .subtitle{{text-align:center;color:#666;font-size:13px;margin-bottom:24px}}
  table{{width:100%;border-collapse:collapse;margin-top:16px}}
  td{{padding:10px 14px;border-bottom:1px solid #eee}}
  td:first-child{{color:#555;font-weight:600;width:45%}}
  .amount{{font-size:22px;font-weight:bold;color:#2e7d32;text-align:center;margin:20px 0}}
  .footer{{text-align:center;color:#999;font-size:12px;margin-top:24px}}
  .badge{{display:inline-block;background:#e8f5e9;color:#2e7d32;padding:4px 12px;border-radius:12px;font-weight:bold}}
</style></head>
<body><div class="receipt">
  <div class="logo">🎓 Smart Fee Collection Engine</div>
  <div class="subtitle">Official Payment Receipt</div>
  <h2>Payment Confirmed</h2>
  <div class="amount">₹{float(p['amount']):,.0f} <span class="badge">✓ PAID</span></div>
  <table>
    <tr><td>Receipt No.</td><td><strong>{p['receipt_no']}</strong></td></tr>
    <tr><td>Transaction ID</td><td>{p['txn_id']}</td></tr>
    <tr><td>Student Name</td><td>{p['name']}</td></tr>
    <tr><td>Student ID</td><td>{p['student_id']}</td></tr>
    <tr><td>Department</td><td>{p['department']} — Year {p['year']}</td></tr>
    <tr><td>Email</td><td>{p['email']}</td></tr>
    <tr><td>Payment Method</td><td>{p['method']}</td></tr>
    <tr><td>Date & Time</td><td>{p['paid_at']}</td></tr>
    <tr><td>Status</td><td><span class="badge">✓ Success</span></td></tr>
  </table>
  <div class="footer">This is a computer-generated receipt. Keep it for your records.<br>
  Smart Fee Collection Engine © 2025</div>
</div></body></html>"""

    buf = io.BytesIO(html.encode())
    return send_file(buf, mimetype="text/html",
                     as_attachment=True, download_name=f"receipt_{receipt_no}.html")


@app.route("/api/student/emi/apply", methods=["POST"])
@login_required
def apply_emi():
    sid  = session["student_id"]
    data = request.get_json()
    installments = int(data.get("installments", 3))

    db  = get_db()
    fee = db.execute("SELECT * FROM fee_records WHERE student_id=?", (sid,)).fetchone()
    existing = db.execute(
        "SELECT * FROM emi_plans WHERE student_id=? AND status='Pending'", (sid,)
    ).fetchone()

    if existing:
        db.close()
        return jsonify({"success": False, "error": "EMI application already pending"}), 400

    per = round(fee["pending_fee"] / installments, 2)
    db.execute("""
        INSERT INTO emi_plans (student_id, total_amount, installments, per_installment, status)
        VALUES (?,?,?,?,'Pending')
    """, (sid, fee["pending_fee"], installments, per))
    db.execute("UPDATE students SET installment_plan='Yes' WHERE student_id=?", (sid,))
    db.commit()
    db.close()
    return jsonify({"success": True, "per_installment": per, "message": "EMI application submitted!"})


@app.route("/api/student/chat", methods=["POST"])
def student_chat():
    """Chatbot endpoint — queries DB and returns fee info."""
    data    = request.get_json()
    message = data.get("message", "").lower()
    sid     = session.get("student_id") or data.get("student_id", "")

    if not sid:
        return jsonify({"reply": "Please log in first to access your fee information."})

    db  = get_db()
    row = db.execute("""
        SELECT s.name, f.total_fee, f.paid_amount, f.pending_fee,
               f.due_date, f.fee_status, f.last_payment_date, f.defaulter_status
        FROM students s JOIN fee_records f ON s.student_id=f.student_id
        WHERE s.student_id=?
    """, (sid,)).fetchone()
    db.close()

    if not row:
        return jsonify({"reply": "Student record not found."})

    name      = row["name"].split()[0]
    total     = f"₹{float(row['total_fee']):,.0f}"
    paid      = f"₹{float(row['paid_amount']):,.0f}"
    pending   = f"₹{float(row['pending_fee']):,.0f}"
    due       = row["due_date"]
    last_paid = row["last_payment_date"]
    status    = row["fee_status"]

    reply = ""
    if any(w in message for w in ["pending", "due", "remaining", "balance", "unpaid"]):
        reply = f"Hi {name}! 👋 Your pending fee amount is **{pending}**."
        if float(row["pending_fee"]) == 0:
            reply = f"Great news {name}! 🎉 You have **no pending fees**. All fees are fully paid!"
    elif any(w in message for w in ["last payment", "last paid", "paid when", "paid on"]):
        reply = f"Your last payment was recorded on **{last_paid}**."
    elif any(w in message for w in ["total", "how much total", "full fee"]):
        reply = f"Your total fee for this year is **{total}**. You have paid **{paid}** so far."
    elif any(w in message for w in ["next due", "due date", "deadline", "when due"]):
        reply = f"Your next fee due date is **{due}**."
    elif any(w in message for w in ["status", "fee status", "my status"]):
        reply = f"Your current fee status is **{status}**."
    elif any(w in message for w in ["hello", "hi", "hey", "help"]):
        reply = f"Hello {name}! 👋 I'm your fee assistant. You can ask me about:\n• Pending fees\n• Total fees\n• Due dates\n• Payment history\n• Fee status"
    else:
        reply = (f"Hi {name}! Here's your fee summary:\n\n"
                 f"📊 **Total Fee:** {total}\n"
                 f"✅ **Paid:** {paid}\n"
                 f"⏳ **Pending:** {pending}\n"
                 f"📅 **Due Date:** {due}\n"
                 f"🔖 **Status:** {status}")

    return jsonify({"reply": reply})

# ─────────────────────────────────────────────────────────────
# ADMIN APIs
# ─────────────────────────────────────────────────────────────

@app.route("/api/admin/students")
@admin_required
def admin_students():
    db  = get_db()
    search = request.args.get("search", "")
    dept   = request.args.get("dept", "")
    status = request.args.get("status", "")

    query = """SELECT s.*, f.total_fee, f.paid_amount, f.pending_fee,
                      f.due_date, f.fee_status, f.defaulter_status,
                      f.last_payment_date, f.reminder_sent
               FROM students s JOIN fee_records f ON s.student_id=f.student_id
               WHERE 1=1"""
    params = []

    if search:
        query += " AND (s.student_id LIKE ? OR s.name LIKE ? OR s.email LIKE ?)"
        params += [f"%{search}%", f"%{search}%", f"%{search}%"]
    if dept:
        query += " AND s.department=?"
        params.append(dept)
    if status:
        query += " AND f.fee_status=?"
        params.append(status)

    rows = db.execute(query + " ORDER BY s.name", params).fetchall()
    db.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/admin/analytics")
@admin_required
def admin_analytics():
    db = get_db()

    totals = db.execute("""
        SELECT COUNT(*) as total_students,
               SUM(total_fee) as total_fee,
               SUM(paid_amount) as total_collected,
               SUM(pending_fee) as total_pending
        FROM fee_records
    """).fetchone()

    by_dept = db.execute("""
        SELECT s.department,
               COUNT(*) as count,
               SUM(f.total_fee) as total,
               SUM(f.paid_amount) as collected,
               SUM(f.pending_fee) as pending
        FROM students s JOIN fee_records f ON s.student_id=f.student_id
        GROUP BY s.department ORDER BY total DESC
    """).fetchall()

    by_status = db.execute("""
        SELECT fee_status, COUNT(*) as count, SUM(paid_amount) as amount
        FROM fee_records GROUP BY fee_status
    """).fetchall()

    defaulters = db.execute("""
        SELECT s.student_id, s.name, s.department, s.year,
               f.total_fee, f.pending_fee, f.due_date,
               CAST(julianday('now') - julianday(f.due_date) AS INTEGER) as days_late
        FROM students s JOIN fee_records f ON s.student_id=f.student_id
        WHERE f.defaulter_status='Overdue'
        ORDER BY days_late DESC LIMIT 20
    """).fetchall()

    monthly = db.execute("""
        SELECT strftime('%Y-%m', paid_at) as month,
               SUM(amount) as collected,
               COUNT(*) as transactions
        FROM payments
        GROUP BY month ORDER BY month
    """).fetchall()

    emi_stats = db.execute("""
        SELECT status, COUNT(*) as count, SUM(total_amount) as amount
        FROM emi_plans GROUP BY status
    """).fetchall()

    db.close()

    return jsonify({
        "totals":     dict(totals),
        "by_dept":    [dict(r) for r in by_dept],
        "by_status":  [dict(r) for r in by_status],
        "defaulters": [dict(r) for r in defaulters],
        "monthly":    [dict(r) for r in monthly],
        "emi_stats":  [dict(r) for r in emi_stats],
    })


@app.route("/api/admin/students/<sid>", methods=["PUT"])
@admin_required
def update_student(sid):
    data = request.get_json()
    db   = get_db()

    if "total_fee" in data or "paid_amount" in data:
        total   = float(data.get("total_fee", 0))
        paid    = float(data.get("paid_amount", 0))
        pending = max(0, total - paid)
        status  = "Fully Paid" if pending == 0 else ("Overdue" if data.get("overdue") else "Half Paid")
        db.execute("""
            UPDATE fee_records SET total_fee=?, paid_amount=?, pending_fee=?,
            fee_status=?, updated_at=CURRENT_TIMESTAMP WHERE student_id=?
        """, (total, paid, pending, status, sid))

    db.commit()
    db.close()
    return jsonify({"success": True})


@app.route("/api/admin/emi/<int:eid>", methods=["PUT"])
@admin_required
def update_emi(eid):
    data   = request.get_json()
    action = data.get("action")   # approve | reject | modify
    db     = get_db()

    if action == "approve":
        db.execute("UPDATE emi_plans SET status='Approved', approved_by=? WHERE id=?",
                   (session.get("admin_name", "Admin"), eid))
    elif action == "reject":
        db.execute("UPDATE emi_plans SET status='Rejected' WHERE id=?", (eid,))
    elif action == "modify":
        installments = int(data.get("installments", 3))
        db.execute("""
            UPDATE emi_plans SET installments=?,
            per_installment=total_amount/?,
            status='Approved' WHERE id=?
        """, (installments, installments, eid))

    db.commit()
    db.close()
    return jsonify({"success": True})


@app.route("/api/admin/emi")
@admin_required
def admin_emi():
    db = get_db()
    rows = db.execute("""
        SELECT e.*, s.name, s.department, s.year, s.email
        FROM emi_plans e JOIN students s ON e.student_id=s.student_id
        ORDER BY e.created_at DESC
    """).fetchall()
    db.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/admin/reminder", methods=["POST"])
@admin_required
def send_reminder():
    data = request.get_json()
    sids = data.get("student_ids", [])
    msg  = data.get("message", "Your fee payment is due. Please pay to avoid penalties.")

    db = get_db()
    sent = 0
    for sid in sids:
        db.execute("""
            INSERT INTO reminders (student_id, message, channel, status)
            VALUES (?, ?, 'email', 'Sent')
        """, (sid, msg))
        db.execute("UPDATE fee_records SET reminder_sent='Yes' WHERE student_id=?", (sid,))
        sent += 1

    db.commit()
    db.close()
    return jsonify({"success": True, "sent": sent, "message": f"Reminders sent to {sent} students."})


@app.route("/api/admin/upload", methods=["POST"])
@admin_required
def upload_dataset():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f = request.files["file"]
    save_path = os.path.join(BASE_DIR, "data", "smart_fee_collection_final.xlsx")
    f.save(save_path)

    try:
        from load_data import load_excel_to_db
        load_excel_to_db(save_path)
        return jsonify({"success": True, "message": "Dataset uploaded and database refreshed!"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/admin/defaulters")
@admin_required
def admin_defaulters():
    db = get_db()
    rows = db.execute("""
        SELECT s.student_id, s.name, s.department, s.year, s.email, s.parent_phone,
               f.total_fee, f.paid_amount, f.pending_fee, f.due_date,
               CAST(julianday('now') - julianday(f.due_date) AS INTEGER) as days_late
        FROM students s JOIN fee_records f ON s.student_id=f.student_id
        WHERE f.defaulter_status='Overdue'
        ORDER BY days_late DESC
    """).fetchall()
    db.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/admin/reminders/auto", methods=["POST"])
@admin_required
def auto_reminders():
    """Send reminders to all pending/overdue students automatically."""
    db = get_db()
    rows = db.execute("""
        SELECT s.student_id, s.name FROM students s
        JOIN fee_records f ON s.student_id=f.student_id
        WHERE f.fee_status != 'Fully Paid'
    """).fetchall()

    count = 0
    for row in rows:
        db.execute("""
            INSERT INTO reminders (student_id, message, channel, status)
            VALUES (?,?,?,?)
        """, (row["student_id"],
              f"Dear {row['name']}, your fee payment is pending. Please clear dues to avoid late charges.",
              "email", "Sent"))
        count += 1

    db.commit()
    db.close()
    return jsonify({"success": True, "sent": count})


if __name__ == "__main__":
    os.makedirs(os.path.join(BASE_DIR, "data"), exist_ok=True)

    # Auto-load data if DB missing
    if not os.path.exists(DB_PATH):
        import shutil
        src = "/mnt/user-data/uploads/smart_fee_collection_final.xlsx"
        dest = os.path.join(BASE_DIR, "data", "smart_fee_collection_final.xlsx")
        if os.path.exists(src):
            shutil.copy(src, dest)
        from load_data import load_excel_to_db
        load_excel_to_db()

    app.run(debug=True, port=5000, host="0.0.0.0")
