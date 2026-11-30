# Changelog

All notable changes to the Autonomous Library Management System are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [v1.3.1] - 2026-11-30

### Added
- **Collapsible Student Accordion for Active Clearance Queue**:
  - Grouped active issued loan records from `GET /api/admin/records` by `student_email` (Student ID).
  - Each unique student is displayed as a clean, interactive summary row showing:
    - Student ID / Email with avatar badge
    - Active books count badge (e.g., `3 Active Books`)
    - Total aggregated pending fine (`₹<amount>`)
    - Highest risk level badge (`Low` / `Medium` / `High`) across their active loans
    - Smoothly animated expand/collapse chevron icon
  - Nested tables smoothly expand to display loan-level details: Book Title, Issue Date, Due Date, Fine (₹), Return Risk, and Checkout / Return Book action.
  - **State Persistence Across Returns**: Retains expanded student state in memory across book returns so administrators can clear multiple loans for the same student consecutively without re-expanding rows.
- **CSS Design System Enhancements (`static/css/style.css`)**:
  - Added styles for `.accordion-container`, `.accordion-item`, `.accordion-header`, `.accordion-chevron`, `.accordion-collapse`, and embedded `.nested-table` with keyboard accessibility and responsive layouts.

---

## [v1.3.0] - 2026-11-30

### Added
- **AI Library Demand Forecasting for Inventory Procurement**:
  - Offline model training script `ml/train_demand_model.py` generating 36 months of category-level library circulation data across 5 canonical categories (`Fiction`, `History`, `Cooking`, `Reference`, `Science`) with features `[category_encoded, month, lag_1_borrows, lag_2_borrows, is_exam_month]`.
  - Trained `RandomForestRegressor` model achieving a validation MAE of ~3.47 borrows; persisted with category mappings to `ml/demand_forecast_model.pkl`.
- **Admin Inventory Demand Forecasting Endpoint (`GET /api/admin/demand-forecast`)**:
  - Protected admin endpoint aggregating real-time Firestore book inventory stock by category.
  - Predicts next month's borrowing demand using the Random Forest Regressor model and computes recommended procurement quantities using:
    `recommended_order = max(0, ceil(predicted_demand * 1.2) - current_total_copies)`.
- **Admin Dashboard AI Procurement Forecast Table**:
  - Interactive table in `templates/admin_dashboard.html` and `static/js/admin.js` rendering Category, Current Stock, Predicted Next-Month Demand, and Recommended Copies to Order.
  - Visual badges (`.badge-procure-alert` and `.badge-procure-info`) highlighting books requiring procurement reorders.
  - Integrated with live inventory updates, book deletions, book returns, and manual synchronization.
- **Automated Unit Tests**:
  - Extended `tests/test_library_logic.py` with tests verifying valid probability bounds (0–100%) for overdue risk scoring and non-negative integer order quantities for inventory procurement forecasting.

---

## [v1.2.0] - 2026-11-29

### Added
- **Duplicate Issue & 3-Book Borrowing Limit Guard**:
  - Enforced in `POST /api/issue` preventing students from borrowing duplicate active titles or exceeding 3 concurrent issued books.
  - User-friendly error messaging displayed on student frontend.
- **Admin Summary KPI Cards**:
  - Top metric cards in the Admin Dashboard tracking Total Catalog Titles, Total Available Copies, and Active Issued Books in real time.
- **Predictive Overdue Risk Scoring**:
  - Logistic regression model trained on loan features to assign real-time risk scores (0–100%) and risk tiers (Low, Medium, High).
  - Color-coded Return Risk badges in admin clearance queue.

---

## [v1.1.0] - 2026-11-28

### Added
- **Admin Book Deletion Endpoint (`DELETE /api/books/<book_id>`)**:
  - Protected endpoint requiring administrator privileges.
  - Validates that all copies are in the library (`available_copies == total_copies`) before allowing deletion. Returns `400 Bad Request` if any copies remain issued to students.
- **Admin UI Book Delete Action**:
  - Red **Delete** action button (`.btn-danger`) on every book row in the Live Inventory table.
  - Interactive confirmation prompt before deletion and real-time inventory table refresh.
- **Student Loan Return History (`GET /api/student/history/<email>`)**:
  - Dedicated endpoint fetching all historical returned books for a student.
  - Preserves completed borrowings upon return rather than deleting records.
- **Student Dashboard History View**:
  - **Returned Books History** table in the student portal displaying Book Title, Issue Date, Return Date, and `.badge-returned` status badge.
  - Integrated into initial load, manual synchronization, and live polling routines.
- **Automated Unit Test Suite (`tests/test_library_logic.py`)**:
  - Built-in `unittest` suite covering overdue fine calculations (0 days = ₹0, 4 days = ₹20).
  - Book availability validation (`available_copies > 0`).
  - Route protection checks verifying unauthenticated redirection for `/admin` and `/student`.
- **CSS Design System Updates**:
  - Added `.btn-danger` button styling with hover and active states.
  - Added `.badge-returned` light green status badge component.

### Changed
- **Return Clearance Flow (`POST /api/admin/checkout-return`)**:
  - Updates loan record status to `'returned'` and populates `return_date` (and `returned_at`) with today's ISO date instead of hard-deleting records.
- **Documentation**:
  - Added "Running Tests" documentation and v1.1.0 feature updates to `README.md`.
  - Added header comment to `requirements.txt`.

---

## [v1.3.1] - 2026-11-30

### Added
- **Collapsible Student Accordion for Active Clearance Queue**:
  - Grouped active issued loan records from `GET /api/admin/records` by `student_email` (Student ID).
  - Each unique student is displayed as a clean, interactive summary row showing:
    - Student ID / Email with avatar badge
    - Active books count badge (e.g., `3 Active Books`)
    - Total aggregated pending fine (`₹<amount>`)
    - Highest risk level badge (`Low` / `Medium` / `High`) across their active loans
    - Smoothly animated expand/collapse chevron icon
  - Nested tables smoothly expand to display loan-level details: Book Title, Issue Date, Due Date, Fine (₹), Return Risk, and Checkout / Return Book action.
  - **State Persistence Across Returns**: Retains expanded student state in memory across book returns so administrators can clear multiple loans for the same student consecutively without re-expanding rows.
- **CSS Design System Enhancements (`static/css/style.css`)**:
  - Added styles for `.accordion-container`, `.accordion-item`, `.accordion-header`, `.accordion-chevron`, `.accordion-collapse`, and embedded `.nested-table` with keyboard accessibility and responsive layouts.

---

## [v1.3.0] - 2026-11-30

### Added
- **AI Library Demand Forecasting for Inventory Procurement**:
  - Offline model training script `ml/train_demand_model.py` generating 36 months of category-level library circulation data across 5 canonical categories (`Fiction`, `History`, `Cooking`, `Reference`, `Science`) with features `[category_encoded, month, lag_1_borrows, lag_2_borrows, is_exam_month]`.
  - Trained `RandomForestRegressor` model achieving a validation MAE of ~3.47 borrows; persisted with category mappings to `ml/demand_forecast_model.pkl`.
- **Admin Inventory Demand Forecasting Endpoint (`GET /api/admin/demand-forecast`)**:
  - Protected admin endpoint aggregating real-time Firestore book inventory stock by category.
  - Predicts next month's borrowing demand using the Random Forest Regressor model and computes recommended procurement quantities using:
    `recommended_order = max(0, ceil(predicted_demand * 1.2) - current_total_copies)`.
- **Admin Dashboard AI Procurement Forecast Table**:
  - Interactive table in `templates/admin_dashboard.html` and `static/js/admin.js` rendering Category, Current Stock, Predicted Next-Month Demand, and Recommended Copies to Order.
  - Visual badges (`.badge-procure-alert` and `.badge-procure-info`) highlighting books requiring procurement reorders.
  - Integrated with live inventory updates, book deletions, book returns, and manual synchronization.
- **Automated Unit Tests**:
  - Extended `tests/test_library_logic.py` with tests verifying valid probability bounds (0–100%) for overdue risk scoring and non-negative integer order quantities for inventory procurement forecasting.

---

## [v1.2.0] - 2026-11-29

### Added
- **Duplicate Issue & 3-Book Borrowing Limit Guard**:
  - Enforced in `POST /api/issue` preventing students from borrowing duplicate active titles or exceeding 3 concurrent issued books.
  - User-friendly error messaging displayed on student frontend.
- **Admin Summary KPI Cards**:
  - Top metric cards in the Admin Dashboard tracking Total Catalog Titles, Total Available Copies, and Active Issued Books in real time.
- **Predictive Overdue Risk Scoring**:
  - Logistic regression model trained on loan features to assign real-time risk scores (0–100%) and risk tiers (Low, Medium, High).
  - Color-coded Return Risk badges in admin clearance queue.

---

## [v1.0.0] - 2026-11-22

### Added
- **Dual-Role Firebase Authentication**:
  - Client-side modular Firebase Web SDK v10+ with toggleable tabs for Student and Admin logins.
  - Server-side ID token verification via Firebase Admin SDK with custom clock-drift tolerance patch in PyJWT.
- **Dynamic Administrator Authorization**:
  - Dynamic verification against Firestore `admins` collection with local fallback in `app.py`.
- **Autonomous Student Self-Issue (`POST /api/issue`)**:
  - Real-time catalog search by title, author, ISBN, or RFID tag.
  - One-click autonomous borrowing that creates 14-day loan records in `issued_records` and decrements available inventory copies.
  - Automatic button disabling when inventory reaches 0.
- **Admin Real-Time Dashboard (`GET /api/admin/records` & `POST /api/admin/checkout-return`)**:
  - Live inventory monitoring with dynamic metrics (Total Titles, Available Copies, Active Loans).
  - Add Book form uploading new books to Cloud Firestore.
  - Return clearance queue with instant inventory increment upon return.
- **Automated Overdue Fine Engine**:
  - Dynamic calculation of fines at ₹5 per overdue day beyond the 14-day loan limit.
- **Batch Dataset Seeding (`seed_books.py`)**:
  - Ingestion tool reading `dataset/BooksDatasetClean.csv`.
  - Cleans author prefixes, generates sequential ISBNs/RFID tags, and atomically writes 50 books in under 2 seconds using `db.batch()`.
- **Modern Responsive Design System (`static/css/style.css`)**:
  - Modern typography (`Inter`), responsive CSS Grid/Flexbox layouts, glassmorphic cards, custom tables, status badges, and toast notifications.
