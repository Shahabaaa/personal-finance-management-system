# Personal Finance Management System

A Flask-based personal finance web app with RESTful APIs, secure CRUD operations, validation, and analytical reporting.

The project supports MySQL in production-style setups and defaults to SQLite locally so you can run it immediately.

## Features

- Account and transaction management
- Budget creation and tracking by category and month
- Input validation for API and form submissions
- Analytical dashboard with income, expense, net savings, category spending, monthly trends, and budget usage
- RESTful JSON APIs for accounts, categories, transactions, budgets, and reports
- Seed data for quick demos

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create an `.env` file if you want MySQL:

```bash
DATABASE_URL=mysql+pymysql://finance_user:finance_pass@localhost/personal_finance
SECRET_KEY=change-me
```

Without `DATABASE_URL`, the app uses SQLite at `finance.db`.

## Run

```bash
flask --app app init-db
flask --app app seed-db
flask --app app run --debug
```

Open `http://127.0.0.1:5000`.

## API Examples

```bash
curl http://127.0.0.1:5000/api/reports/summary
curl http://127.0.0.1:5000/api/transactions
```

Create a transaction:

```bash
curl -X POST http://127.0.0.1:5000/api/transactions \
  -H "Content-Type: application/json" \
  -d '{
    "account_id": 1,
    "category_id": 2,
    "type": "expense",
    "amount": 42.50,
    "description": "Groceries",
    "transaction_date": "2026-06-09"
  }'
```

