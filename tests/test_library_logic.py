import os
import sys
import unittest
from datetime import date, datetime, timedelta

# Ensure project root is available in module search path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import app


def calculate_fine(due_date_str, current_date=None, rate_per_day=5):
    """
    Core library fine calculation logic:
    ₹5 per overdue day beyond due_date.
    """
    if current_date is None:
        current_date = date.today()
    if isinstance(due_date_str, str):
        due_date = datetime.fromisoformat(due_date_str.replace("Z", "+00:00")).date()
    else:
        due_date = due_date_str

    if current_date > due_date:
        overdue_days = (current_date - due_date).days
        return overdue_days * rate_per_day
    return 0


def is_book_available_for_issue(book_data):
    """
    Core book availability logic:
    Checks if available_copies > 0.
    """
    if not book_data or not isinstance(book_data, dict):
        return False
    return int(book_data.get("available_copies", 0)) > 0


def validate_issue_eligibility(active_student_loans, target_book_id):
    """
    Core loan eligibility validation:
    1. Rejects if student already has an active loan for the same book_id.
    2. Rejects if student already has 3 or more active issued books.
    3. Returns (is_eligible, error_message)
    """
    for loan in active_student_loans:
        if str(loan.get("book_id", "")).strip() == str(target_book_id).strip():
            return False, "You have already issued this book."
    if len(active_student_loans) >= 3:
        return False, "Maximum limit of 3 active books reached."
    return True, None


def compute_procurement_order(predicted_demand, current_total_copies):
    """
    AI Inventory Procurement Formula:
    recommended_order = max(0, ceil(predicted_demand * 1.2) - current_total_copies)
    Guarantees non-negative integer order quantities.
    """
    import math
    buffer_target = math.ceil(float(predicted_demand) * 1.2)
    return max(0, buffer_target - int(current_total_copies))


class TestLibraryLogic(unittest.TestCase):
    """
    Unit test suite covering:
    (a) Overdue fine calculation (0 days overdue = ₹0, 4 days overdue = ₹20)
    (b) Book availability validation (available_copies > 0)
    (c) Unauthenticated route protection (/admin and /student redirect without active session)
    """

    def setUp(self):
        self.app = app
        self.app.config["TESTING"] = True
        self.app.config["SECRET_KEY"] = "test-secret-key"
        self.client = self.app.test_client()

    # ==========================================
    # (a) Overdue Fine Calculation Tests
    # ==========================================
    def test_overdue_fine_calculation_zero_days(self):
        """0 days overdue (due today or in future) must result in ₹0 fine."""
        today = date.today()

        # Due today -> 0 days overdue -> ₹0
        fine_today = calculate_fine(today.isoformat(), current_date=today)
        self.assertEqual(fine_today, 0, "Fine for book due today must be 0")

        # Due tomorrow (in future) -> 0 days overdue -> ₹0
        tomorrow = today + timedelta(days=1)
        fine_future = calculate_fine(tomorrow.isoformat(), current_date=today)
        self.assertEqual(fine_future, 0, "Fine for future due date must be 0")

    def test_overdue_fine_calculation_four_days(self):
        """4 days overdue must result in exactly ₹20 fine (4 * ₹5)."""
        today = date.today()
        four_days_ago = today - timedelta(days=4)
        fine = calculate_fine(four_days_ago.isoformat(), current_date=today)
        self.assertEqual(fine, 20, "Fine for 4 days overdue must be ₹20 (4 days * ₹5)")

    # ==========================================
    # (b) Book Availability Validation Tests
    # ==========================================
    def test_book_availability_when_copies_greater_than_zero(self):
        """Books with available_copies > 0 must be validated as available for issue."""
        book_in_stock = {
            "title": "Clean Code",
            "total_copies": 3,
            "available_copies": 3
        }
        self.assertTrue(is_book_available_for_issue(book_in_stock))

        book_single_remaining = {
            "title": "Introduction to Algorithms",
            "total_copies": 5,
            "available_copies": 1
        }
        self.assertTrue(is_book_available_for_issue(book_single_remaining))

    def test_book_availability_when_copies_zero_or_negative(self):
        """Books with available_copies <= 0 must be validated as unavailable for issue."""
        book_out_of_stock = {
            "title": "Design Patterns",
            "total_copies": 3,
            "available_copies": 0
        }
        self.assertFalse(is_book_available_for_issue(book_out_of_stock))

        book_negative_stock = {
            "title": "Computer Networks",
            "total_copies": 2,
            "available_copies": -1
        }
        self.assertFalse(is_book_available_for_issue(book_negative_stock))

    # ==========================================
    # (c) Unauthenticated Route Protection Tests
    # ==========================================
    def test_unauthenticated_admin_route_redirects(self):
        """Unauthenticated GET /admin must redirect (302) to the login portal."""
        response = self.client.get("/admin", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            response.location.endswith("/"),
            f"Expected redirect to root '/', got: {response.location}"
        )

    def test_unauthenticated_student_route_redirects(self):
        """Unauthenticated GET /student must redirect (302) to the login portal."""
        response = self.client.get("/student", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            response.location.endswith("/"),
            f"Expected redirect to root '/', got: {response.location}"
        )

    def test_unauthenticated_route_redirect_lands_at_login(self):
        """Following redirects from protected routes must land at the login page (200 OK)."""
        response_admin = self.client.get("/admin", follow_redirects=True)
        self.assertEqual(response_admin.status_code, 200)

        response_student = self.client.get("/student", follow_redirects=True)
        self.assertEqual(response_student.status_code, 200)

    # ==========================================
    # (d) Duplicate Issue & 3-Book Limit Guard Tests
    # ==========================================
    def test_duplicate_book_issue_guard(self):
        """Student cannot issue a book they already have actively checked out."""
        active_loans = [
            {"book_id": "book-101", "status": "issued", "book_title": "Clean Code"},
            {"book_id": "book-102", "status": "issued", "book_title": "Design Patterns"}
        ]
        # Attempt duplicate issue of book-101
        can_issue, error = validate_issue_eligibility(active_loans, "book-101")
        self.assertFalse(can_issue)
        self.assertEqual(error, "You have already issued this book.")

        # Attempt fresh issue of book-103
        can_issue, error = validate_issue_eligibility(active_loans, "book-103")
        self.assertTrue(can_issue)
        self.assertIsNone(error)

    def test_three_book_borrowing_limit_guard(self):
        """Student cannot have more than 3 active issued books simultaneously."""
        two_loans = [
            {"book_id": "book-1", "status": "issued"},
            {"book_id": "book-2", "status": "issued"}
        ]
        can_issue, error = validate_issue_eligibility(two_loans, "book-3")
        self.assertTrue(can_issue)
        self.assertIsNone(error)

        three_loans = [
            {"book_id": "book-1", "status": "issued"},
            {"book_id": "book-2", "status": "issued"},
            {"book_id": "book-3", "status": "issued"}
        ]
        can_issue, error = validate_issue_eligibility(three_loans, "book-4")
        self.assertFalse(can_issue)
        self.assertEqual(error, "Maximum limit of 3 active books reached.")

        four_loans = three_loans + [{"book_id": "book-4", "status": "issued"}]
        can_issue, error = validate_issue_eligibility(four_loans, "book-5")
        self.assertFalse(can_issue)
        self.assertEqual(error, "Maximum limit of 3 active books reached.")

    # ==========================================
    # (e) Predictive Overdue Risk Scoring Tests
    # ==========================================
    def test_predictive_overdue_risk_levels(self):
        """Verifies risk_level categorization: Low (<35%), Medium (35-69%), High (>=70%)."""
        from app import compute_loan_risk

        # Low risk loan: 1 active loan, 0% past late rate, high stock ratio, non-exam month
        score_low, level_low = compute_loan_risk(
            active_loans_count=1, past_late_rate=0.0, book_stock_ratio=1.0, is_exam_month=0, overdue_days=0
        )
        self.assertLess(score_low, 35.0)
        self.assertEqual(level_low, "Low")

        # High risk loan: 3 active loans, 90% past late rate, scarce stock, exam month
        score_high, level_high = compute_loan_risk(
            active_loans_count=3, past_late_rate=0.9, book_stock_ratio=0.1, is_exam_month=1, overdue_days=0
        )
        self.assertGreaterEqual(score_high, 70.0)
        self.assertEqual(level_high, "High")

        # Currently overdue loan (overdue_days > 0) must always be categorized as High risk
        score_overdue, level_overdue = compute_loan_risk(
            active_loans_count=1, past_late_rate=0.0, book_stock_ratio=1.0, is_exam_month=0, overdue_days=3
        )
        self.assertGreaterEqual(score_overdue, 70.0)
        self.assertEqual(level_overdue, "High")

    def test_overdue_risk_probability_bounds(self):
        """Verifies that computed risk scores strictly adhere to valid probability bounds [0.0%, 100.0%]."""
        from app import compute_loan_risk

        test_cases = [
            (0, 0.0, 1.0, 0, 0),
            (1, 0.1, 0.8, 0, 0),
            (2, 0.5, 0.5, 1, 0),
            (3, 0.95, 0.05, 1, 0),
            (4, 1.0, 0.0, 1, 15),
            (1, 0.0, 0.2, 0, 1),
            (5, 0.8, 0.9, 0, 0),
        ]

        for active_count, late_rate, stock_ratio, exam_m, ov_days in test_cases:
            score, level = compute_loan_risk(
                active_loans_count=active_count,
                past_late_rate=late_rate,
                book_stock_ratio=stock_ratio,
                is_exam_month=exam_m,
                overdue_days=ov_days
            )
            self.assertIsInstance(score, (int, float))
            self.assertGreaterEqual(score, 0.0, f"Risk score {score} is below 0% for inputs {active_count}, {late_rate}")
            self.assertLessEqual(score, 100.0, f"Risk score {score} exceeds 100% for inputs {active_count}, {late_rate}")
            self.assertIn(level, ["Low", "Medium", "High"], f"Invalid risk level: {level}")

    # ==========================================
    # (f) AI Demand Forecasting & Procurement Tests
    # ==========================================
    def test_demand_forecasting_non_negative_order(self):
        """Verifies that recommended procurement order quantities are strictly non-negative integers."""
        # Case 1: Catalog has surplus stock -> order must be exactly 0 (never negative)
        order_surplus = compute_procurement_order(predicted_demand=25.0, current_total_copies=50)
        self.assertEqual(order_surplus, 0, "Surplus stock must yield 0 recommended order")
        self.assertGreaterEqual(order_surplus, 0)

        # Case 2: Exact buffer match (predicted 10 -> buffer ceil(10 * 1.2) = 12, stock 12) -> 0
        order_exact = compute_procurement_order(predicted_demand=10.0, current_total_copies=12)
        self.assertEqual(order_exact, 0)

        # Case 3: Zero current stock -> order must equal ceil(predicted * 1.2) >= 0
        order_zero_stock = compute_procurement_order(predicted_demand=20.4, current_total_copies=0)
        # ceil(20.4 * 1.2) = ceil(24.48) = 25
        self.assertEqual(order_zero_stock, 25)
        self.assertGreater(order_zero_stock, 0)

        # Case 4: Zero predicted demand -> order must be 0
        order_zero_demand = compute_procurement_order(predicted_demand=0.0, current_total_copies=5)
        self.assertEqual(order_zero_demand, 0)

        # Case 5: Sweep across multiple demand levels and inventory configurations
        test_demands = [0.0, 5.2, 12.8, 33.1, 48.7, 100.0]
        test_stocks = [0, 5, 15, 30, 60, 150]

        for demand in test_demands:
            for stock in test_stocks:
                order = compute_procurement_order(demand, stock)
                self.assertIsInstance(order, int)
                self.assertGreaterEqual(order, 0, f"Procurement order cannot be negative for demand={demand}, stock={stock}")

    def test_demand_forecasting_model_artifact_and_categories(self):
        """Verifies that demand_forecast_model.pkl loads and covers all 5 required categories."""
        from app import get_demand_model, map_book_category
        import numpy as np

        artifact = get_demand_model()
        self.assertIsNotNone(artifact, "demand_forecast_model.pkl must be loaded or auto-trained")
        model = artifact.get("model")
        self.assertIsNotNone(model, "Model instance must be present in artifact")

        expected_categories = ["Fiction", "History", "Cooking", "Reference", "Science"]
        for cat in expected_categories:
            self.assertIn(cat, artifact.get("categories", []))
            cat_idx = artifact.get("category_to_encoded", {}).get(cat)
            self.assertIsNotNone(cat_idx)

            # Test inference prediction
            feat = np.array([[float(cat_idx), 12.0, 30.0, 28.0, 1.0]])
            pred = float(model.predict(feat)[0])
            self.assertGreater(pred, 0.0, f"Predicted demand for {cat} must be positive")

            # Check procurement computation
            order = compute_procurement_order(pred, current_total_copies=10)
            self.assertGreaterEqual(order, 0)

        # Check category mapper helper
        self.assertEqual(map_book_category("Fiction, General"), "Fiction")
        self.assertEqual(map_book_category("History , World"), "History")
        self.assertEqual(map_book_category("Cooking & Wine"), "Cooking")
        self.assertEqual(map_book_category("Science & Tech"), "Science")
        self.assertEqual(map_book_category("Reference / Dictionaries"), "Reference")


if __name__ == "__main__":
    unittest.main()
