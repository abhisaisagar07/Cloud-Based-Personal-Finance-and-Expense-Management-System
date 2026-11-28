"""
Project 10 - Cloud-Based Personal Finance and Expense Management System
CDIS Cloud Project - Shark

A multi-user finance tracker:
  - Register / login (hashed passwords, per-user data isolation)
  - Record income & expenditure, categorised transactions
  - Define monthly budgets per category, with overspend warnings
  - Financial summaries: totals, balance, category & monthly breakdown, CSV export
  - /health endpoint for the Application Load Balancer health check
  - Structured request/error logging with response times (for CloudWatch Logs
    metric filters and alarms)

Storage: SQLite on a persistent volume (locally ./data, on AWS an EBS volume
mounted at /data). Swap DATABASE_URL for RDS PostgreSQL in production - see
docs/AWS_DEPLOYMENT.md - the table schema is identical.
Run locally:  pip install -r requirements.txt && python app.py
"""
import csv
import io
import logging
import os
import sqlite3
import time
from functools import wraps

from flask import (Flask, g, jsonify, redirect, render_template_string,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-me-in-production")

DB_PATH = os.environ.get("DATABASE_PATH", os.path.join("data", "finance.db"))
CATEGORIES = ["Food", "Travel", "Bills", "Shopping", "Rent", "Health",
              "Entertainment", "Salary", "Business", "Other"]

# ---------- Logging (CloudWatch-ready: one line per request, with latency) --
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("finance-tracker")


@app.before_request
def _start_timer():
    g.t0 = time.time()


@app.after_request
def _log_request(resp):
    ms = (time.time() - getattr(g, "t0", time.time())) * 1000
    log.info("request method=%s path=%s status=%s response_ms=%.1f user=%s",
             request.method, request.path, resp.status_code, ms,
             session.get("user", "-"))
    if resp.status_code >= 500:
        log.error("server_error path=%s status=%s", request.path, resp.status_code)
    return resp


# ---------- Database ---------------------------------------------------------
def db():
    if "db" not in g:
        os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")  # safer for concurrent users
    return g.db


@app.teardown_appcontext
def _close(_exc):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def init_db():
    conn = sqlite3.connect(DB_PATH) if DB_PATH != ":memory:" else db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS transactions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id),
        kind TEXT NOT NULL CHECK(kind IN ('income','expense')),
        amount REAL NOT NULL CHECK(amount > 0),
        category TEXT NOT NULL,
        note TEXT DEFAULT '',
        txn_date TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS budgets(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id),
        category TEXT NOT NULL,
        month TEXT NOT NULL,               -- YYYY-MM
        limit_amount REAL NOT NULL CHECK(limit_amount >= 0),
        UNIQUE(user_id, category, month));
    """)
    conn.commit()
    if DB_PATH != ":memory:":
        conn.close()


# ---------- Auth -------------------------------------------------------------
def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if "uid" not in session:
            return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapper


BASE = """<!doctype html><title>Finance Tracker</title>
<style>body{font-family:Arial,sans-serif;max-width:900px;margin:24px auto;padding:0 14px}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:6px;text-align:left}
.bar{background:#e33;height:18px}.barbg{background:#eee;width:100%}.ok{color:green}.warn{color:#c00}
nav a{margin-right:12px}</style>
<nav><a href="/dashboard">Dashboard</a><a href="/transactions">Transactions</a>
<a href="/budgets">Budgets</a><a href="/summary">Summary</a><a href="/export.csv">Export CSV</a>
<a href="/logout">Logout</a></nav><hr>{{body|safe}}"""


def page(body):
    return render_template_string(BASE, body=body)


@app.route("/health")
def health():
    try:
        db().execute("SELECT 1")
        return jsonify(status="ok", database="ok"), 200
    except Exception as exc:  # ALB must see 500 so it replaces a sick instance
        log.error("health_check_failed error=%s", exc)
        return jsonify(status="error", database=str(exc)), 500


@app.route("/")
def index():
    return redirect(url_for("dashboard" if "uid" in session else "login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    msg = ""
    if request.method == "POST":
        u, p = request.form["username"].strip(), request.form["password"]
        if len(u) < 3 or len(p) < 6:
            msg = "Username needs 3+ chars, password 6+ chars."
        else:
            try:
                db().execute("INSERT INTO users(username,password_hash) VALUES(?,?)",
                             (u, generate_password_hash(p)))
                db().commit()
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                msg = "That username is already taken."
    return page(f"<h2>Register</h2><p>{msg}</p>"
                "<form method=post><input name=username placeholder=Username required> "
                "<input name=password type=password placeholder=Password required> "
                "<button>Create account</button></form>"
                "<p>Already registered? <a href='/login'>Login</a></p>")


@app.route("/login", methods=["GET", "POST"])
def login():
    msg = ""
    if request.method == "POST":
        row = db().execute("SELECT * FROM users WHERE username=?",
                           (request.form["username"].strip(),)).fetchone()
        if row and check_password_hash(row["password_hash"], request.form["password"]):
            session["uid"], session["user"] = row["id"], row["username"]
            return redirect(url_for("dashboard"))
        msg = "Wrong username or password."
        log.warning("login_failed username=%s", request.form.get("username"))
    return page(f"<h2>Login</h2><p>{msg}</p>"
                "<form method=post><input name=username placeholder=Username required> "
                "<input name=password type=password placeholder=Password required> "
                "<button>Login</button></form>"
                "<p>New user? <a href='/register'>Register</a></p>")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- Core features ----------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    uid = session["uid"]
    inc = db().execute("SELECT COALESCE(SUM(amount),0) s FROM transactions WHERE user_id=? AND kind='income'", (uid,)).fetchone()["s"]
    exp = db().execute("SELECT COALESCE(SUM(amount),0) s FROM transactions WHERE user_id=? AND kind='expense'", (uid,)).fetchone()["s"]
    cats = db().execute("SELECT category, SUM(amount) s FROM transactions WHERE user_id=? AND kind='expense' GROUP BY category ORDER BY s DESC", (uid,)).fetchall()
    rows = "".join(f"<tr><td>{c['category']}</td><td>{c['s']:.2f}</td></tr>" for c in cats)
    return page(f"<h2>Dashboard - {session['user']}</h2>"
                f"<p>Total income: <b>{inc:.2f}</b> &nbsp; Total expense: <b>{exp:.2f}</b> "
                f"&nbsp; Balance: <b>{inc-exp:.2f}</b></p>"
                f"<h3>Expense by category</h3><table><tr><th>Category</th><th>Amount</th></tr>{rows}</table>")


@app.route("/transactions", methods=["GET", "POST"])
@login_required
def transactions():
    uid = session["uid"]
    if request.method == "POST":
        amount = float(request.form["amount"])
        if amount <= 0:
            return page("<p class=warn>Amount must be positive.</p><a href='/transactions'>Back</a>")
        db().execute("INSERT INTO transactions(user_id,kind,amount,category,note,txn_date) VALUES(?,?,?,?,?,?)",
                     (uid, request.form["kind"], amount, request.form["category"],
                      request.form.get("note", ""), request.form["txn_date"]))
        db().commit()
        return redirect(url_for("transactions"))
    txns = db().execute("SELECT * FROM transactions WHERE user_id=? ORDER BY txn_date DESC, id DESC", (uid,)).fetchall()
    opts = "".join(f"<option>{c}</option>" for c in CATEGORIES)
    rows = "".join(
        f"<tr><td>{t['txn_date']}</td><td>{t['kind']}</td><td>{t['category']}</td>"
        f"<td>{t['amount']:.2f}</td><td>{t['note']}</td>"
        f"<td><form method=post action='/transactions/{t['id']}/delete'><button>Delete</button></form></td></tr>"
        for t in txns)
    return page("<h2>Add transaction</h2>"
                "<form method=post><select name=kind><option>income</option><option>expense</option></select> "
                f"<input name=amount type=number step=0.01 min=0.01 placeholder=Amount required> "
                f"<select name=category>{opts}</select> "
                "<input name=txn_date type=date required> <input name=note placeholder=Note> "
                "<button>Add</button></form>"
                f"<h3>History</h3><table><tr><th>Date</th><th>Type</th><th>Category</th><th>Amount</th><th>Note</th><th></th></tr>{rows}</table>")


@app.route("/transactions/<int:tid>/delete", methods=["POST"])
@login_required
def delete_txn(tid):
    db().execute("DELETE FROM transactions WHERE id=? AND user_id=?", (tid, session["uid"]))
    db().commit()
    return redirect(url_for("transactions"))


@app.route("/budgets", methods=["GET", "POST"])
@login_required
def budgets():
    uid = session["uid"]
    if request.method == "POST":
        db().execute("INSERT INTO budgets(user_id,category,month,limit_amount) VALUES(?,?,?,?) "
                     "ON CONFLICT(user_id,category,month) DO UPDATE SET limit_amount=excluded.limit_amount",
                     (uid, request.form["category"], request.form["month"], float(request.form["limit_amount"])))
        db().commit()
        return redirect(url_for("budgets"))
    rows = ""
    for b in db().execute("SELECT * FROM budgets WHERE user_id=? ORDER BY month DESC", (uid,)).fetchall():
        spent = db().execute("SELECT COALESCE(SUM(amount),0) s FROM transactions WHERE user_id=? AND kind='expense' AND category=? AND substr(txn_date,1,7)=?",
                             (uid, b["category"], b["month"])).fetchone()["s"]
        pct = (spent / b["limit_amount"] * 100) if b["limit_amount"] else 0
        flag = "<span class=warn>OVER BUDGET</span>" if pct > 100 else "<span class=ok>Within budget</span>"
        rows += (f"<tr><td>{b['month']}</td><td>{b['category']}</td><td>{b['limit_amount']:.2f}</td>"
                 f"<td>{spent:.2f}</td><td>{pct:.0f}% {flag}</td>"
                 f"<td><div class=barbg><div class=bar style='width:{min(pct,100):.0f}%'></div></div></td></tr>")
    opts = "".join(f"<option>{c}</option>" for c in CATEGORIES)
    return page("<h2>Set monthly budget</h2>"
                f"<form method=post><select name=category>{opts}</select> "
                "<input name=month type=month required> "
                "<input name=limit_amount type=number step=0.01 min=0 placeholder='Limit' required> "
                "<button>Save budget</button></form>"
                f"<h3>Budgets</h3><table><tr><th>Month</th><th>Category</th><th>Limit</th><th>Spent</th><th>Status</th><th>Usage</th></tr>{rows}</table>")


def summary_data(uid):
    inc = db().execute("SELECT COALESCE(SUM(amount),0) s FROM transactions WHERE user_id=? AND kind='income'", (uid,)).fetchone()["s"]
    exp = db().execute("SELECT COALESCE(SUM(amount),0) s FROM transactions WHERE user_id=? AND kind='expense'", (uid,)).fetchone()["s"]
    by_cat = db().execute("SELECT category, kind, SUM(amount) s FROM transactions WHERE user_id=? GROUP BY category, kind", (uid,)).fetchall()
    by_month = db().execute("SELECT substr(txn_date,1,7) m, kind, SUM(amount) s FROM transactions WHERE user_id=? GROUP BY m, kind ORDER BY m", (uid,)).fetchall()
    return {"total_income": inc, "total_expense": exp, "balance": inc - exp,
            "by_category": [dict(r) for r in by_cat],
            "by_month": [dict(r) for r in by_month]}


@app.route("/summary")
@login_required
def summary():
    d = summary_data(session["uid"])
    cat = "".join(f"<tr><td>{r['category']}</td><td>{r['kind']}</td><td>{r['s']:.2f}</td></tr>" for r in d["by_category"])
    mon = "".join(f"<tr><td>{r['m']}</td><td>{r['kind']}</td><td>{r['s']:.2f}</td></tr>" for r in d["by_month"])
    return page(f"<h2>Financial summary</h2><p>Income {d['total_income']:.2f} | Expense {d['total_expense']:.2f} | "
                f"<b>Balance {d['balance']:.2f}</b></p>"
                f"<h3>By category</h3><table><tr><th>Category</th><th>Type</th><th>Total</th></tr>{cat}</table>"
                f"<h3>By month</h3><table><tr><th>Month</th><th>Type</th><th>Total</th></tr>{mon}</table>")


@app.route("/api/summary")
@login_required
def api_summary():
    return jsonify(summary_data(session["uid"]))


@app.route("/export.csv")
@login_required
def export_csv():
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "type", "category", "amount", "note"])
    for t in db().execute("SELECT * FROM transactions WHERE user_id=? ORDER BY txn_date", (session["uid"],)):
        w.writerow([t["txn_date"], t["kind"], t["category"], f"{t['amount']:.2f}", t["note"]])
    from flask import Response
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=transactions.csv"})


@app.errorhandler(500)
def on_500(e):
    log.error("unhandled_error path=%s error=%s", request.path, e)
    return page("<h2>Something went wrong - the error has been logged.</h2>"), 500


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
