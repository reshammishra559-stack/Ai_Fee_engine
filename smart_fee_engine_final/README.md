# 🎓 Smart Fee Collection Engine
**Production-ready College Fee Management System**
Academic Year 2024–25 | 256 Students | 6 Departments

---

## 📁 Project Structure

```
smart_fee_engine/
├── backend/
│   ├── app.py                  ← Flask REST API (all endpoints)
│   └── requirements.txt
├── frontend/
│   ├── index.html              ← Login page (Student + Admin)
│   ├── student/
│   │   └── dashboard.html      ← Student panel
│   └── admin/
│       └── dashboard.html      ← Admin panel
├── database/
│   ├── loader.py               ← Excel → SQLite converter
│   ├── smart_fee_collection_final.xlsx
│   └── fee_engine.db           ← Auto-generated SQLite DB
├── n8n_workflows/
│   ├── chatbot_workflow.json   ← n8n AI chatbot workflow
│   └── email_reminder_workflow.json ← Daily email reminders
└── README.md
```

---

## 🚀 Quick Start (Local Setup)

### Step 1 — Python Backend

```bash
cd smart_fee_engine/backend
pip install -r requirements.txt
python app.py
```

Flask starts on **http://127.0.0.1:5000**

The database is auto-bootstrapped from the Excel file on first run.

### Step 2 — Frontend

Open `frontend/index.html` in a browser, or serve with VS Code Live Server:

```bash
# Option A: Python simple server
cd smart_fee_engine/frontend
python -m http.server 5500

# Option B: VS Code Live Server (recommended)
# Right-click index.html → "Open with Live Server"
```

Open **http://localhost:5500**

---

## 🔐 Default Credentials

| Role    | Username / ID | Password   |
|---------|---------------|------------|
| Admin   | `admin`       | `admin123` |
| Student | `AIML001`     | `aiml001`  |
| Student | `CSE001`      | `cse001`   |
| Student | `MECH001`     | `mech001`  |

> **Student login rule:** Password = lowercase Student ID (e.g., AIML005 → aiml005)

---

## 📡 REST API Endpoints

| Method | Endpoint                    | Auth    | Description                  |
|--------|-----------------------------|---------|------------------------------|
| POST   | `/login`                    | None    | Student or Admin login       |
| POST   | `/logout`                   | Session | Logout                       |
| GET    | `/student/dashboard`        | Student | Full fee summary             |
| GET    | `/student/history`          | Student | Payment history              |
| POST   | `/student/payment`          | Student | Process fee payment          |
| GET    | `/student/receipt/<id>`     | Student | Download receipt HTML        |
| POST   | `/student/emi/apply`        | Student | Apply for EMI plan           |
| GET    | `/admin/students`           | Admin   | All students (with filters)  |
| GET    | `/admin/analytics`          | Admin   | Full analytics data          |
| GET    | `/admin/defaulters`         | Admin   | Defaulter list               |
| PUT    | `/admin/students/<id>`      | Admin   | Edit fee record              |
| POST   | `/admin/reminders`          | Admin   | Send reminders to all        |
| GET    | `/admin/emi`                | Admin   | All EMI plan requests        |
| PUT    | `/admin/emi/<id>`           | Admin   | Approve/reject EMI plan      |
| POST   | `/admin/upload`             | Admin   | Upload new Excel dataset     |
| POST   | `/admin/check-defaulters`   | Admin   | Auto-mark overdue defaulters |
| POST   | `/chatbot`                  | None    | AI chatbot query             |

---

## 🗄 Database Schema

```sql
students     (id, name, department, year, email, phone, password, scholarship)
fee_structure (student_id, total_fee, paid_amount, pending_fee, due_date, 
               fee_status, defaulter_status, installment_plan, ...)
payments      (id, student_id, amount, method, txn_id, receipt_no, paid_at)
emi_plans     (id, student_id, total_amount, installments, amount_per_emi, status)
reminders     (id, student_id, type, message, sent_at)
admins        (id, username, password, role)
```

---

## 📊 Dataset Details

- **256 students** across 6 departments
- **Departments:** AIML, CSE, Civil, Mechanical, Electronics, Other
- **Fee Status:** Fully Paid / Half Paid / Overdue
- **Features:** Scholarship amounts, installment plans, payment methods, due dates

---

## 🤖 n8n Automation Setup

### Import Workflows

1. Start n8n: `npx n8n` (or Docker: `docker run -p 5678:5678 n8nio/n8n`)
2. Open http://localhost:5678
3. Import → paste JSON from `n8n_workflows/chatbot_workflow.json`
4. Import → paste JSON from `n8n_workflows/email_reminder_workflow.json`

### Chatbot Webhook
- Webhook URL: `http://localhost:5678/webhook/fee-chatbot`
- POST body: `{"message": "pending fees?", "student_id": "AIML001"}`

### Email Reminders
- Configure SMTP credentials in n8n (Settings → Credentials → Email SMTP)
- Activate the workflow → runs daily at 9AM
- Sends overdue alerts to all students with pending fees

---

## 💳 Payment Gateway (Razorpay Simulation)

The system includes a **Razorpay mock integration** in the student panel.

For real Razorpay integration, replace the simulation in `student/dashboard.html`:

```javascript
// Replace processPayment() with:
const options = {
  key: "YOUR_RAZORPAY_KEY",
  amount: amount * 100, // paise
  currency: "INR",
  name: "Smart Fee Engine",
  description: "Fee Payment",
  handler: async function(response) {
    // Send response.razorpay_payment_id to /student/payment
    await fetch(`${API}/student/payment`, {
      method: "POST", credentials: "include",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({amount, method: "Razorpay", txn_id: response.razorpay_payment_id})
    });
  }
};
const rzp = new Razorpay(options);
rzp.open();
```

---

## 🏗 Tech Stack

| Layer      | Technology                          |
|------------|-------------------------------------|
| Frontend   | HTML5, CSS3, Vanilla JavaScript     |
| Charts     | Chart.js 4.4                        |
| Backend    | Python 3.11 + Flask 3.0             |
| Database   | SQLite (via Python sqlite3)         |
| Data       | Pandas + OpenPyXL (Excel loader)    |
| Automation | n8n (chatbot + email workflows)     |
| Auth       | Flask sessions (SHA-256 passwords)  |
| Payments   | Razorpay simulation (mock)          |

---

## ✅ Feature Checklist

### Student Panel
- [x] Login with Student ID or Email
- [x] Personal profile view
- [x] Fee summary dashboard (total/paid/pending)
- [x] Payment progress bar
- [x] Online payment (simulated Razorpay)
- [x] Payment history table
- [x] Receipt download
- [x] EMI plan application
- [x] Due date reminders
- [x] AI chatbot assistant
- [x] Overdue alerts

### Admin Panel
- [x] Secure admin login
- [x] Analytics dashboard
- [x] All students table with search/filter
- [x] Edit fee records
- [x] Upload new dataset
- [x] Send reminders
- [x] EMI plan approval/rejection
- [x] Defaulter list
- [x] Auto-sync defaulters
- [x] Chart.js analytics (5 chart types)

### Charts & Analytics
- [x] Monthly Collection Trend (Bar Chart)
- [x] Paid vs Pending (Doughnut)
- [x] Department-wise Fees (Grouped Bar)
- [x] Fee Status Distribution (Pie)
- [x] Student fee breakdown (Student panel Doughnut)

### Automation
- [x] n8n chatbot workflow
- [x] n8n email reminder workflow (daily cron)
- [x] Auto defaulter detection API
- [x] Reminder logging to database

---

## 📝 Notes for Final Year Project

1. **Security:** For production, replace SHA-256 with bcrypt, use JWT tokens instead of Flask sessions, add HTTPS.
2. **Payment:** Replace simulation with real Razorpay/Stripe SDK.
3. **Email:** Configure SMTP (Gmail/SendGrid) in n8n for live emails.
4. **Deployment:** Deploy Flask on Render/Railway, SQLite on same server (or migrate to PostgreSQL).
5. **Scalability:** SQLite handles ~50K records. For larger deployments, migrate to PostgreSQL.

---

*Smart Fee Collection Engine © 2025 | Built as Final Year Project*
