"""Tests for Project 10 - run: python -m unittest test_app -v"""
import os, tempfile, unittest
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
import app as app_module
app_module.init_db()

class FinanceTest(unittest.TestCase):
    def setUp(self):
        self.c = app_module.app.test_client()

    def register_login(self, user="shark"):
        self.c.post("/register", data={"username": user, "password": "secret123"})
        return self.c.post("/login", data={"username": user, "password": "secret123"})

    def test_health(self):
        self.assertEqual(self.c.get("/health").status_code, 200)
        self.assertEqual(self.c.get("/health").json["status"], "ok")

    def test_register_login_dashboard(self):
        r = self.register_login()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.c.get("/dashboard").status_code, 200)

    def test_wrong_password_rejected(self):
        self.c.post("/register", data={"username": "badpw", "password": "secret123"})
        r = self.c.post("/login", data={"username": "badpw", "password": "wrong"})
        self.assertIn(b"Wrong username or password", r.data)

    def test_transaction_and_summary_math(self):
        self.register_login("mathuser")
        self.c.post("/transactions", data={"kind": "income", "amount": "50000", "category": "Salary", "txn_date": "2026-11-01", "note": "Nov salary"})
        self.c.post("/transactions", data={"kind": "expense", "amount": "1200", "category": "Food", "txn_date": "2026-11-02", "note": "Groceries"})
        self.c.post("/transactions", data={"kind": "expense", "amount": "800", "category": "Travel", "txn_date": "2026-11-03", "note": "Bus pass"})
        d = self.c.get("/api/summary").json
        self.assertEqual(d["total_income"], 50000)
        self.assertEqual(d["total_expense"], 2000)
        self.assertEqual(d["balance"], 48000)

    def test_budget_overspend_flag(self):
        self.register_login("budgetuser")
        self.c.post("/budgets", data={"category": "Food", "month": "2026-11", "limit_amount": "1000"})
        self.c.post("/transactions", data={"kind": "expense", "amount": "1500", "category": "Food", "txn_date": "2026-11-05", "note": "Party"})
        self.assertIn(b"OVER BUDGET", self.c.get("/budgets").data)

    def test_users_are_isolated(self):
        self.register_login("user_a")
        self.c.post("/transactions", data={"kind": "income", "amount": "9999", "category": "Salary", "txn_date": "2026-11-01", "note": "A only"})
        self.c.get("/logout")
        self.register_login("user_b")
        d = self.c.get("/api/summary").json
        self.assertEqual(d["total_income"], 0)  # B must not see A's money

    def test_csv_export(self):
        self.register_login("csvuser")
        self.c.post("/transactions", data={"kind": "expense", "amount": "250", "category": "Bills", "txn_date": "2026-11-04", "note": "Electricity"})
        r = self.c.get("/export.csv")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Electricity", r.data)

    def test_login_required(self):
        self.c.get("/logout")
        self.assertEqual(self.c.get("/dashboard").status_code, 302)

if __name__ == "__main__":
    unittest.main()
