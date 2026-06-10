from datetime import date
from decimal import Decimal

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from marshmallow import Schema, ValidationError, fields, validates, validates_schema
from sqlalchemy import extract, func

from config import Config
from models import Account, Budget, Category, Transaction, db


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    db.init_app(app)

    register_cli(app)
    register_pages(app)
    register_api(app)

    return app


class AccountSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True)
    account_type = fields.Str(required=True)
    balance = fields.Decimal(as_string=True, load_default=Decimal("0.00"))

    @validates("name")
    def validate_name(self, value):
        if not value.strip():
            raise ValidationError("Account name is required.")


class CategorySchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True)
    type = fields.Str(required=True)

    @validates("type")
    def validate_type(self, value):
        if value not in {"income", "expense"}:
            raise ValidationError("Category type must be income or expense.")


class TransactionSchema(Schema):
    id = fields.Int(dump_only=True)
    account_id = fields.Int(required=True)
    category_id = fields.Int(required=True)
    type = fields.Str(required=True)
    amount = fields.Decimal(required=True, as_string=True)
    description = fields.Str(load_default="")
    transaction_date = fields.Date(load_default=date.today)
    created_at = fields.DateTime(dump_only=True)

    @validates("type")
    def validate_type(self, value):
        if value not in {"income", "expense"}:
            raise ValidationError("Transaction type must be income or expense.")

    @validates("amount")
    def validate_amount(self, value):
        if value <= 0:
            raise ValidationError("Amount must be greater than zero.")

    @validates_schema
    def validate_relationships(self, data, **kwargs):
        account = db.session.get(Account, data.get("account_id"))
        category = db.session.get(Category, data.get("category_id"))
        if not account:
            raise ValidationError({"account_id": ["Account does not exist."]})
        if not category:
            raise ValidationError({"category_id": ["Category does not exist."]})
        if category.type != data.get("type"):
            raise ValidationError({"category_id": ["Category type must match transaction type."]})


class BudgetSchema(Schema):
    id = fields.Int(dump_only=True)
    category_id = fields.Int(required=True)
    month = fields.Int(required=True)
    year = fields.Int(required=True)
    amount = fields.Decimal(required=True, as_string=True)

    @validates("month")
    def validate_month(self, value):
        if value < 1 or value > 12:
            raise ValidationError("Month must be between 1 and 12.")

    @validates("year")
    def validate_year(self, value):
        if value < 2000:
            raise ValidationError("Year must be 2000 or later.")

    @validates("amount")
    def validate_amount(self, value):
        if value <= 0:
            raise ValidationError("Amount must be greater than zero.")

    @validates_schema
    def validate_category(self, data, **kwargs):
        category = db.session.get(Category, data.get("category_id"))
        if not category:
            raise ValidationError({"category_id": ["Category does not exist."]})
        if category.type != "expense":
            raise ValidationError({"category_id": ["Budgets can only be assigned to expense categories."]})


account_schema = AccountSchema()
category_schema = CategorySchema()
transaction_schema = TransactionSchema()
budget_schema = BudgetSchema()


def validation_error(error):
    return jsonify({"error": "Validation failed", "details": error.messages}), 400


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        print("Database initialized.")

    @app.cli.command("seed-db")
    def seed_db():
        db.create_all()
        if Account.query.count():
            print("Database already contains data.")
            return

        checking = Account(name="Main Checking", account_type="checking", balance=Decimal("2500.00"))
        savings = Account(name="Emergency Savings", account_type="savings", balance=Decimal("6000.00"))
        salary = Category(name="Salary", type="income")
        freelance = Category(name="Freelance", type="income")
        groceries = Category(name="Groceries", type="expense")
        rent = Category(name="Rent", type="expense")
        transport = Category(name="Transport", type="expense")
        utilities = Category(name="Utilities", type="expense")

        db.session.add_all([checking, savings, salary, freelance, groceries, rent, transport, utilities])
        db.session.flush()

        transactions = [
            Transaction(account_id=checking.id, category_id=salary.id, type="income", amount=Decimal("4200.00"), description="Monthly salary", transaction_date=date(2026, 6, 1)),
            Transaction(account_id=checking.id, category_id=freelance.id, type="income", amount=Decimal("650.00"), description="Design project", transaction_date=date(2026, 6, 6)),
            Transaction(account_id=checking.id, category_id=rent.id, type="expense", amount=Decimal("1500.00"), description="Apartment rent", transaction_date=date(2026, 6, 2)),
            Transaction(account_id=checking.id, category_id=groceries.id, type="expense", amount=Decimal("225.40"), description="Weekly groceries", transaction_date=date(2026, 6, 4)),
            Transaction(account_id=checking.id, category_id=transport.id, type="expense", amount=Decimal("95.00"), description="Metro card", transaction_date=date(2026, 6, 5)),
            Transaction(account_id=checking.id, category_id=utilities.id, type="expense", amount=Decimal("180.75"), description="Electricity and water", transaction_date=date(2026, 6, 8)),
        ]
        budgets = [
            Budget(category_id=groceries.id, month=6, year=2026, amount=Decimal("500.00")),
            Budget(category_id=rent.id, month=6, year=2026, amount=Decimal("1500.00")),
            Budget(category_id=transport.id, month=6, year=2026, amount=Decimal("200.00")),
            Budget(category_id=utilities.id, month=6, year=2026, amount=Decimal("250.00")),
        ]
        db.session.add_all(transactions + budgets)
        db.session.commit()
        print("Seed data inserted.")


def register_pages(app):
    @app.get("/")
    def dashboard():
        today = date.today()
        report = build_summary_report(today.month, today.year)
        return render_template(
            "dashboard.html",
            report=report,
            accounts=Account.query.order_by(Account.name).all(),
            categories=Category.query.order_by(Category.type, Category.name).all(),
            transactions=Transaction.query.order_by(Transaction.transaction_date.desc()).limit(10).all(),
            budgets=Budget.query.order_by(Budget.year.desc(), Budget.month.desc()).all(),
            today=today,
        )

    @app.post("/transactions")
    def create_transaction_form():
        payload = request.form.to_dict()
        payload["account_id"] = int(payload["account_id"])
        payload["category_id"] = int(payload["category_id"])
        payload["amount"] = Decimal(payload["amount"])
        payload["transaction_date"] = date.fromisoformat(payload["transaction_date"])
        data = transaction_schema.load(payload)
        transaction = Transaction(**data)
        apply_transaction_to_account(transaction, is_new=True)
        db.session.add(transaction)
        db.session.commit()
        return redirect(url_for("dashboard"))

    @app.post("/budgets")
    def create_budget_form():
        payload = request.form.to_dict()
        payload["category_id"] = int(payload["category_id"])
        payload["month"] = int(payload["month"])
        payload["year"] = int(payload["year"])
        payload["amount"] = Decimal(payload["amount"])
        data = budget_schema.load(payload)
        budget = Budget(**data)
        db.session.add(budget)
        db.session.commit()
        return redirect(url_for("dashboard"))


def register_api(app):
    @app.errorhandler(ValidationError)
    def handle_validation_error(error):
        return validation_error(error)

    @app.get("/api/accounts")
    def list_accounts():
        return jsonify(account_schema.dump(Account.query.order_by(Account.name).all(), many=True))

    @app.post("/api/accounts")
    def create_account():
        data = account_schema.load(request.get_json() or {})
        account = Account(**data)
        db.session.add(account)
        db.session.commit()
        return jsonify(account_schema.dump(account)), 201

    @app.put("/api/accounts/<int:account_id>")
    def update_account(account_id):
        account = get_or_404(Account, account_id)
        data = account_schema.load(request.get_json() or {})
        account.name = data["name"]
        account.account_type = data["account_type"]
        account.balance = data["balance"]
        db.session.commit()
        return jsonify(account_schema.dump(account))

    @app.delete("/api/accounts/<int:account_id>")
    def delete_account(account_id):
        account = get_or_404(Account, account_id)
        db.session.delete(account)
        db.session.commit()
        return "", 204

    @app.get("/api/categories")
    def list_categories():
        return jsonify(category_schema.dump(Category.query.order_by(Category.type, Category.name).all(), many=True))

    @app.post("/api/categories")
    def create_category():
        data = category_schema.load(request.get_json() or {})
        category = Category(**data)
        db.session.add(category)
        db.session.commit()
        return jsonify(category_schema.dump(category)), 201

    @app.put("/api/categories/<int:category_id>")
    def update_category(category_id):
        category = get_or_404(Category, category_id)
        data = category_schema.load(request.get_json() or {})
        category.name = data["name"]
        category.type = data["type"]
        db.session.commit()
        return jsonify(category_schema.dump(category))

    @app.delete("/api/categories/<int:category_id>")
    def delete_category(category_id):
        category = get_or_404(Category, category_id)
        db.session.delete(category)
        db.session.commit()
        return "", 204

    @app.get("/api/transactions")
    def list_transactions():
        transactions = Transaction.query.order_by(Transaction.transaction_date.desc()).all()
        return jsonify(transaction_schema.dump(transactions, many=True))

    @app.post("/api/transactions")
    def create_transaction():
        data = transaction_schema.load(request.get_json() or {})
        transaction = Transaction(**data)
        apply_transaction_to_account(transaction, is_new=True)
        db.session.add(transaction)
        db.session.commit()
        return jsonify(transaction_schema.dump(transaction)), 201

    @app.put("/api/transactions/<int:transaction_id>")
    def update_transaction(transaction_id):
        transaction = get_or_404(Transaction, transaction_id)
        apply_transaction_to_account(transaction, is_new=False, reverse=True)
        data = transaction_schema.load(request.get_json() or {})
        transaction.account_id = data["account_id"]
        transaction.category_id = data["category_id"]
        transaction.type = data["type"]
        transaction.amount = data["amount"]
        transaction.description = data["description"]
        transaction.transaction_date = data["transaction_date"]
        apply_transaction_to_account(transaction, is_new=False)
        db.session.commit()
        return jsonify(transaction_schema.dump(transaction))

    @app.delete("/api/transactions/<int:transaction_id>")
    def delete_transaction(transaction_id):
        transaction = get_or_404(Transaction, transaction_id)
        apply_transaction_to_account(transaction, is_new=False, reverse=True)
        db.session.delete(transaction)
        db.session.commit()
        return "", 204

    @app.get("/api/budgets")
    def list_budgets():
        budgets = Budget.query.order_by(Budget.year.desc(), Budget.month.desc()).all()
        return jsonify(budget_schema.dump(budgets, many=True))

    @app.post("/api/budgets")
    def create_budget():
        data = budget_schema.load(request.get_json() or {})
        budget = Budget(**data)
        db.session.add(budget)
        db.session.commit()
        return jsonify(budget_schema.dump(budget)), 201

    @app.put("/api/budgets/<int:budget_id>")
    def update_budget(budget_id):
        budget = get_or_404(Budget, budget_id)
        data = budget_schema.load(request.get_json() or {})
        budget.category_id = data["category_id"]
        budget.month = data["month"]
        budget.year = data["year"]
        budget.amount = data["amount"]
        db.session.commit()
        return jsonify(budget_schema.dump(budget))

    @app.delete("/api/budgets/<int:budget_id>")
    def delete_budget(budget_id):
        budget = get_or_404(Budget, budget_id)
        db.session.delete(budget)
        db.session.commit()
        return "", 204

    @app.get("/api/reports/summary")
    def summary_report():
        month = request.args.get("month", default=date.today().month, type=int)
        year = request.args.get("year", default=date.today().year, type=int)
        return jsonify(build_summary_report(month, year))


def get_or_404(model, object_id):
    item = db.session.get(model, object_id)
    if item is None:
        abort(404, description=f"{model.__name__} not found")
    return item


def apply_transaction_to_account(transaction, is_new, reverse=False):
    account = db.session.get(Account, transaction.account_id)
    multiplier = -1 if reverse else 1
    delta = transaction.amount if transaction.type == "income" else -transaction.amount
    account.balance += multiplier * delta


def money(value):
    return float(value or 0)


def build_summary_report(month, year):
    income = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.type == "income",
        extract("month", Transaction.transaction_date) == month,
        extract("year", Transaction.transaction_date) == year,
    ).scalar()
    expenses = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.type == "expense",
        extract("month", Transaction.transaction_date) == month,
        extract("year", Transaction.transaction_date) == year,
    ).scalar()

    by_category_rows = db.session.query(Category.name, func.sum(Transaction.amount)).join(Transaction).filter(
        Transaction.type == "expense",
        extract("month", Transaction.transaction_date) == month,
        extract("year", Transaction.transaction_date) == year,
    ).group_by(Category.name).order_by(func.sum(Transaction.amount).desc()).all()

    budget_rows = Budget.query.filter_by(month=month, year=year).join(Category).order_by(Category.name).all()
    budget_usage = []
    for budget in budget_rows:
        spent = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
            Transaction.category_id == budget.category_id,
            Transaction.type == "expense",
            extract("month", Transaction.transaction_date) == month,
            extract("year", Transaction.transaction_date) == year,
        ).scalar()
        amount = money(budget.amount)
        spent_float = money(spent)
        budget_usage.append(
            {
                "category": budget.category.name,
                "budget": amount,
                "spent": spent_float,
                "remaining": amount - spent_float,
                "used_percent": round((spent_float / amount) * 100, 1) if amount else 0,
            }
        )

    return {
        "month": month,
        "year": year,
        "income": money(income),
        "expenses": money(expenses),
        "net": money(income) - money(expenses),
        "category_spending": [{"category": name, "amount": money(amount)} for name, amount in by_category_rows],
        "budget_usage": budget_usage,
        "account_balances": [{"name": account.name, "balance": money(account.balance)} for account in Account.query.order_by(Account.name).all()],
    }


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
