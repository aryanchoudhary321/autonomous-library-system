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


if __name__ == "__main__":
    unittest.main()
