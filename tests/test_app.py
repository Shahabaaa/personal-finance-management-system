import unittest

from app import create_app
from models import Account, Category, db


class TestConfig:
    TESTING = True
    SECRET_KEY = "test"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False


class FinanceAppTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            account = Account(name="Checking", account_type="checking", balance=1000)
            income = Category(name="Salary", type="income")
            expense = Category(name="Groceries", type="expense")
            db.session.add_all([account, income, expense])
            db.session.commit()
            self.account_id = account.id
            self.income_category_id = income.id
            self.expense_category_id = expense.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_dashboard_renders(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Money dashboard", response.data)

    def test_create_transaction_updates_account_balance(self):
        response = self.client.post(
            "/api/transactions",
            json={
                "account_id": self.account_id,
                "category_id": self.expense_category_id,
                "type": "expense",
                "amount": "125.50",
                "description": "Market",
                "transaction_date": "2026-06-09",
            },
        )

        self.assertEqual(response.status_code, 201)
        with self.app.app_context():
            account = db.session.get(Account, self.account_id)
            self.assertEqual(float(account.balance), 874.5)

    def test_transaction_rejects_mismatched_category_type(self):
        response = self.client.post(
            "/api/transactions",
            json={
                "account_id": self.account_id,
                "category_id": self.income_category_id,
                "type": "expense",
                "amount": "50.00",
                "transaction_date": "2026-06-09",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Category type must match transaction type", response.get_data(as_text=True))

    def test_summary_report(self):
        self.client.post(
            "/api/transactions",
            json={
                "account_id": self.account_id,
                "category_id": self.expense_category_id,
                "type": "expense",
                "amount": "75.00",
                "description": "Food",
                "transaction_date": "2026-06-09",
            },
        )

        response = self.client.get("/api/reports/summary?month=6&year=2026")
        data = response.get_json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(data["expenses"], 75.0)
        self.assertEqual(data["category_spending"][0]["category"], "Groceries")


if __name__ == "__main__":
    unittest.main()
