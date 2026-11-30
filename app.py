import os
import math
import joblib
import numpy as np
from datetime import datetime, date, timedelta, timezone
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from firebase_config import db, auth
import firebase_admin.auth

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "autonomous-library-secret-key-2026")

# ==========================================
# ML OVERDUE RISK MODEL CONFIGURATION
# ==========================================
ML_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml", "overdue_risk_model.pkl")
_risk_model = None

def get_risk_model():
    """
    Returns the trained LogisticRegression pipeline, auto-training it if missing.
    """
    global _risk_model
    if _risk_model is None:
        if not os.path.exists(ML_MODEL_PATH):
            try:
                from ml.train_risk_model import train_and_save_model
                print("[ML] Overdue risk model not found. Auto-training now...")
                _risk_model, _ = train_and_save_model(ML_MODEL_PATH)
            except Exception as e:
                print(f"[ML ERROR] Failed to auto-train risk model: {e}")
                return None
        else:
            try:
                _risk_model = joblib.load(ML_MODEL_PATH)
                print(f"[ML] Overdue risk model loaded from {ML_MODEL_PATH}")
            except Exception as e:
                print(f"[ML ERROR] Failed to load risk model: {e}")
                return None
    return _risk_model

# Load or auto-train on startup
get_risk_model()


def compute_loan_risk(active_loans_count, past_late_rate, book_stock_ratio, is_exam_month, overdue_days=0):
    """
    Predicts overdue risk_score (0.0 - 100.0%) and risk_level (Low < 35%, Medium 35–69%, High >= 70%)
    using the trained StandardScaler + LogisticRegression pipeline.
    """
    model = get_risk_model()
    if model is not None:
        try:
            features = np.array([[
                float(active_loans_count),
                float(past_late_rate),
                float(book_stock_ratio),
                float(is_exam_month)
            ]])
            prob = float(model.predict_proba(features)[0][1])
        except Exception as e:
            print(f"[ML ERROR] Prediction error: {e}")
            prob = 0.25
    else:
        # Heuristic fallback if model unavailable
        prob = min(max(0.15 + (active_loans_count * 0.1) + (past_late_rate * 0.4) + ((1.0 - book_stock_ratio) * 0.15) + (0.1 if is_exam_month else 0.0), 0.05), 0.95)

    # If the loan is already overdue past its due date, risk probability is naturally elevated
    if overdue_days > 0:
        prob = max(prob, 0.85 + min(overdue_days * 0.03, 0.14))

    risk_score = round(min(max(prob * 100.0, 0.0), 100.0), 1)

    if risk_score < 35.0:
        risk_level = "Low"
    elif risk_score < 70.0:
        risk_level = "Medium"
    else:
        risk_level = "High"

    return risk_score, risk_level


# ==========================================
# ML DEMAND FORECASTING MODEL CONFIGURATION
# ==========================================
DEMAND_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml", "demand_forecast_model.pkl")
_demand_artifact = None

def get_demand_model():
    """
    Returns the trained RandomForestRegressor artifact for category demand forecasting,
    auto-training it if missing.
    """
    global _demand_artifact
    if _demand_artifact is None:
        if not os.path.exists(DEMAND_MODEL_PATH):
            try:
                from ml.train_demand_model import train_and_save_demand_model
                print("[ML] Demand forecast model not found. Auto-training now...")
                _demand_artifact, _ = train_and_save_demand_model(DEMAND_MODEL_PATH)
            except Exception as e:
                print(f"[ML ERROR] Failed to auto-train demand model: {e}")
                return None
        else:
            try:
                _demand_artifact = joblib.load(DEMAND_MODEL_PATH)
                print(f"[ML] Demand forecast model loaded from {DEMAND_MODEL_PATH}")
            except Exception as e:
                print(f"[ML ERROR] Failed to load demand model: {e}")
                return None
    return _demand_artifact

# Load or auto-train on startup
get_demand_model()


def map_book_category(cat_str):
    """
    Normalizes arbitrary category strings into one of the 5 canonical categories:
    [Fiction, History, Cooking, Reference, Science].
    """
    if not cat_str or not isinstance(cat_str, str):
        return "Fiction"
    s = cat_str.strip().lower()
    if any(k in s for k in ["science", "tech", "comput", "math", "physics", "biology"]):
        return "Science"
    if any(k in s for k in ["history", "biograph", "memoir", "war", "civil"]):
        return "History"
    if any(k in s for k in ["cook", "food", "culinary", "recipe", "baking"]):
        return "Cooking"
    if any(k in s for k in ["reference", "dictionar", "encyclop", "handbook", "guide"]):
        return "Reference"
    return "Fiction"


# ==========================================
# ADMIN CONFIGURATION
# Add authorized administrator emails here:
# ==========================================
ADMIN_EMAILS = [
    "admin@library.com",
    # "aryan@library.com",
    # "librarian@library.com",
]


# ==========================================
# AUTHENTICATION & PAGE ROUTING
# ==========================================

@app.route("/")
def login():
    # If already authenticated, redirect to appropriate portal
    if "role" in session:
        if session["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        elif session["role"] == "student":
            return redirect(url_for("student_dashboard"))
    return render_template("login.html")


@app.route("/api/verify-login", methods=["POST"])
def verify_login():
    data = request.get_json(silent=True) or {}
    id_token = data.get("idToken")
    selected_role = (data.get("selectedRole") or "student").strip().lower()

    if not id_token:
        return jsonify({"success": False, "message": "Missing ID token."}), 400

    try:
        # Verify the Firebase ID token with clock_skew_seconds tolerance for local system time differences
        decoded_token = firebase_admin.auth.verify_id_token(id_token, clock_skew_seconds=60)
        user_email = decoded_token.get("email", "").strip()
        uid = decoded_token.get("uid", "")
    except Exception as e:
        return jsonify({"success": False, "message": f"Token verification failed: {str(e)}"}), 401

    # Role validation
    if selected_role == "admin":
        user_email_clean = user_email.strip().lower()
        is_admin = False

        # 1. Check local config fallback
        if user_email_clean in [e.strip().lower() for e in ADMIN_EMAILS]:
            is_admin = True

        # 2. Check Firestore 'admins' collection
        if not is_admin:
            try:
                # Check direct document ID (e.g. admins/user@email.com)
                doc_snap = db.collection("admins").document(user_email_clean).get()
                if doc_snap.exists:
                    is_admin = True
                else:
                    # Check document with matching email field
                    query_snap = db.collection("admins").where("email", "==", user_email_clean).limit(1).get()
                    if len(query_snap) > 0:
                        is_admin = True
            except Exception:
                pass

        if not is_admin:
            return jsonify({
                "success": False,
                "message": "Access denied: This email is not registered in the administrator database."
            }), 403
        role = "admin"
        redirect_url = "/admin"
    else:
        role = "student"
        redirect_url = "/student"

    # Store user credentials in session
    session["user_email"] = user_email
    session["role"] = role
    session["uid"] = uid

    return jsonify({
        "success": True,
        "redirect": redirect_url
    })


@app.route("/admin")
def admin_dashboard():
    # Protect admin dashboard: redirect to login if not admin
    if session.get("role") != "admin":
        return redirect(url_for("login"))
    return render_template(
        "admin_dashboard.html",
        user_email=session.get("user_email", "admin@library.com"),
        role=session.get("role", "admin")
    )


@app.route("/student")
def student_dashboard():
    # Protect student dashboard: redirect to login if not student
    if session.get("role") != "student":
        return redirect(url_for("login"))
    return render_template(
        "student_dashboard.html",
        user_email=session.get("user_email", ""),
        role=session.get("role", "student")
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ==========================================
# BOOKS CATALOG REST API
# ==========================================

@app.route("/api/books", methods=["GET", "POST"])
def handle_books():
    if request.method == "GET":
        try:
            books_ref = db.collection("books").stream()
            books = []
            for doc in books_ref:
                book = doc.to_dict()
                book["id"] = doc.id
                books.append(book)
            return jsonify(books)
        except Exception as e:
            return jsonify({"success": False, "message": f"Failed to fetch books: {str(e)}"}), 500

    # POST /api/books (Admin adds a book)
    try:
        data = request.get_json(silent=True) or request.form.to_dict() or {}
        title = str(data.get("title", "")).strip()
        author = str(data.get("author", "")).strip()
        isbn = str(data.get("isbn", "")).strip()
        rfid_tag = str(data.get("rfid_tag", "")).strip()

        if not title or not author:
            return jsonify({"success": False, "message": "Title and author are required."}), 400

        try:
            total_copies = int(data.get("total_copies", 1))
        except (ValueError, TypeError):
            total_copies = 1

        if total_copies < 1:
            total_copies = 1

        available_copies = total_copies

        book_data = {
            "title": title,
            "author": author,
            "isbn": isbn,
            "rfid_tag": rfid_tag,
            "total_copies": total_copies,
            "available_copies": available_copies,
            "created_at": datetime.now(timezone.utc).isoformat()
        }

        update_time, doc_ref = db.collection("books").add(book_data)
        return jsonify({
            "success": True,
            "message": "Book added successfully.",
            "id": doc_ref.id,
            "book": {**book_data, "id": doc_ref.id}
        }), 201

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to add book: {str(e)}"}), 500


@app.route("/api/books/<book_id>", methods=["DELETE"])
def delete_book(book_id):
    """
    Admin Delete Book:
    Protected for admin role. Deletes a book document from Firestore if it has no
    active issued records (available_copies == total_copies), otherwise returns a 400 error.
    """
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Access denied: Administrator privileges required."}), 403

    try:
        book_id = str(book_id).strip()
        if not book_id:
            return jsonify({"success": False, "message": "book_id is required."}), 400

        book_ref = db.collection("books").document(book_id)
        book_snap = book_ref.get()

        if not book_snap.exists:
            return jsonify({"success": False, "message": "Book not found."}), 404

        book_data = book_snap.to_dict()
        available_copies = int(book_data.get("available_copies", 0))
        total_copies = int(book_data.get("total_copies", 0))

        # Check if any copies are currently issued
        if available_copies != total_copies:
            issued_count = total_copies - available_copies
            return jsonify({
                "success": False,
                "message": f"Cannot delete book: {issued_count} copy(ies) are currently issued to students. All copies must be returned first."
            }), 400

        # Delete book from Firestore
        book_ref.delete()

        return jsonify({
            "success": True,
            "message": f"Book '{book_data.get('title', 'Untitled')}' successfully deleted from inventory."
        })

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to delete book: {str(e)}"}), 500


# ==========================================
# AUTONOMOUS ISSUE & RETURN REST API
# ==========================================

@app.route("/api/issue", methods=["POST"])
def issue_book():
    """
    Autonomous self-checkout for students:
    Accepts book_id and student_email, checks available_copies > 0,
    decrements available_copies by 1 in books, and creates an issued_records document.
    """
    try:
        data = request.get_json(silent=True) or request.form.to_dict() or {}
        book_id = str(data.get("book_id", "")).strip()
        student_email = str(data.get("student_email") or session.get("user_email") or "").strip()

        if not book_id:
            return jsonify({"success": False, "error": "book_id is required.", "message": "book_id is required."}), 400
        if not student_email:
            return jsonify({"success": False, "error": "student_email is required.", "message": "student_email is required."}), 400

        # Query existing active issued records for this student BEFORE issuing
        active_student_loans = []
        user_records_stream = db.collection("issued_records").where("student_email", "==", student_email).stream()
        for rec in user_records_stream:
            rec_data = rec.to_dict() or {}
            if rec_data.get("status") == "issued":
                active_student_loans.append(rec_data)

        # Guard 1: Duplicate issue check (already has active loan for the same book_id)
        for loan in active_student_loans:
            if str(loan.get("book_id", "")).strip() == book_id:
                return jsonify({
                    "success": False,
                    "error": "You have already issued this book.",
                    "message": "You have already issued this book."
                }), 400

        # Guard 2: Borrowing limit check (maximum 3 active books)
        if len(active_student_loans) >= 3:
            return jsonify({
                "success": False,
                "error": "Maximum limit of 3 active books reached.",
                "message": "Maximum limit of 3 active books reached."
            }), 400

        # Retrieve book from Firestore
        book_ref = db.collection("books").document(book_id)
        book_snap = book_ref.get()

        if not book_snap.exists:
            return jsonify({"success": False, "message": "Book not found."}), 404

        book_data = book_snap.to_dict()
        available_copies = int(book_data.get("available_copies", 0))

        if available_copies <= 0:
            return jsonify({"success": False, "message": "No copies available for issue."}), 400

        # Decrement available_copies by 1
        book_ref.update({"available_copies": available_copies - 1})

        # Calculate issue date (today) and due date (14 days from today)
        today = date.today()
        due_date = today + timedelta(days=14)

        record_data = {
            "student_email": student_email,
            "book_id": book_id,
            "book_title": book_data.get("title", "Untitled Book"),
            "issue_date": today.isoformat(),
            "due_date": due_date.isoformat(),
            "status": "issued"
        }

        update_time, record_ref = db.collection("issued_records").add(record_data)

        return jsonify({
            "success": True,
            "message": "Book issued successfully.",
            "record_id": record_ref.id,
            "record": {**record_data, "id": record_ref.id}
        }), 201

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to issue book: {str(e)}"}), 500


@app.route("/api/student/records/<email>", methods=["GET"])
def get_student_records(email):
    """
    Fetches all issued_records where student_email == email and status == 'issued',
    dynamically calculating fine_amount at ₹5 per overdue day and predictive overdue risk.
    """
    try:
        email = email.strip()
        records = []
        today = date.today()
        is_exam_month = 1 if datetime.now().month in [4, 5, 11, 12] else 0

        # Query all records for this student to determine active count and historical late rate
        docs = list(db.collection("issued_records").where("student_email", "==", email).stream())

        active_docs = []
        returned_count = 0
        late_returned_count = 0

        for doc in docs:
            data = doc.to_dict()
            data["id"] = doc.id
            status = data.get("status")
            if status == "issued":
                active_docs.append(data)
            elif status == "returned":
                returned_count += 1
                ret_date = data.get("return_date") or data.get("returned_at", "")
                due_d = data.get("due_date", "")
                if ret_date and due_d and ret_date > due_d:
                    late_returned_count += 1

        active_loans_count = len(active_docs)
        past_late_rate = (late_returned_count / returned_count) if returned_count > 0 else 0.15

        # Cache book stock ratios to minimize Firestore reads
        book_cache = {}

        for data in active_docs:
            due_date_str = data.get("due_date", "")
            fine_amount = 0
            overdue_days = 0

            if due_date_str:
                try:
                    due_date_obj = datetime.fromisoformat(due_date_str.replace("Z", "+00:00")).date()
                    if today > due_date_obj:
                        overdue_days = (today - due_date_obj).days
                        fine_amount = overdue_days * 5
                except Exception:
                    pass

            # Resolve book stock ratio
            book_id = str(data.get("book_id", "")).strip()
            if book_id not in book_cache:
                try:
                    book_snap = db.collection("books").document(book_id).get()
                    if book_snap.exists:
                        b_dict = book_snap.to_dict() or {}
                        tot = float(b_dict.get("total_copies", 1))
                        avail = float(b_dict.get("available_copies", 0))
                        book_cache[book_id] = min(max(avail / tot if tot > 0 else 0.5, 0.0), 1.0)
                    else:
                        book_cache[book_id] = 0.5
                except Exception:
                    book_cache[book_id] = 0.5
            book_stock_ratio = book_cache[book_id]

            # Compute ML risk score and level
            risk_score, risk_level = compute_loan_risk(
                active_loans_count=active_loans_count,
                past_late_rate=past_late_rate,
                book_stock_ratio=book_stock_ratio,
                is_exam_month=is_exam_month,
                overdue_days=overdue_days
            )

            data["fine_amount"] = fine_amount
            data["overdue_days"] = overdue_days
            data["risk_score"] = risk_score
            data["risk_level"] = risk_level
            records.append(data)

        return jsonify(records)

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to fetch student records: {str(e)}"}), 500


@app.route("/api/admin/records", methods=["GET"])
def get_admin_records():
    """
    Fetches all issued_records where status == 'issued' across all students,
    including calculated overdue days, fine amounts, and predictive overdue risk.
    """
    try:
        records = []
        today = date.today()
        is_exam_month = 1 if datetime.now().month in [4, 5, 11, 12] else 0

        all_docs = list(db.collection("issued_records").stream())

        # Precompute active loan counts and past late rates per student
        student_active_counts = {}
        student_returned_counts = {}
        student_late_counts = {}

        active_loans = []

        for doc in all_docs:
            data = doc.to_dict()
            data["id"] = doc.id
            s_email = str(data.get("student_email", "")).strip().lower()
            status = data.get("status")

            if status == "issued":
                active_loans.append(data)
                student_active_counts[s_email] = student_active_counts.get(s_email, 0) + 1
            elif status == "returned":
                student_returned_counts[s_email] = student_returned_counts.get(s_email, 0) + 1
                ret_date = data.get("return_date") or data.get("returned_at", "")
                due_d = data.get("due_date", "")
                if ret_date and due_d and ret_date > due_d:
                    student_late_counts[s_email] = student_late_counts.get(s_email, 0) + 1

        book_cache = {}

        for data in active_loans:
            s_email = str(data.get("student_email", "")).strip().lower()
            due_date_str = data.get("due_date", "")
            fine_amount = 0
            overdue_days = 0

            if due_date_str:
                try:
                    due_date_obj = datetime.fromisoformat(due_date_str.replace("Z", "+00:00")).date()
                    if today > due_date_obj:
                        overdue_days = (today - due_date_obj).days
                        fine_amount = overdue_days * 5
                except Exception:
                    pass

            # Resolve book stock ratio
            book_id = str(data.get("book_id", "")).strip()
            if book_id not in book_cache:
                try:
                    book_snap = db.collection("books").document(book_id).get()
                    if book_snap.exists:
                        b_dict = book_snap.to_dict() or {}
                        tot = float(b_dict.get("total_copies", 1))
                        avail = float(b_dict.get("available_copies", 0))
                        book_cache[book_id] = min(max(avail / tot if tot > 0 else 0.5, 0.0), 1.0)
                    else:
                        book_cache[book_id] = 0.5
                except Exception:
                    book_cache[book_id] = 0.5
            book_stock_ratio = book_cache[book_id]

            # Compute student features
            active_loans_count = student_active_counts.get(s_email, 1)
            ret_total = student_returned_counts.get(s_email, 0)
            ret_late = student_late_counts.get(s_email, 0)
            past_late_rate = (ret_late / ret_total) if ret_total > 0 else 0.15

            # Compute ML risk score and level
            risk_score, risk_level = compute_loan_risk(
                active_loans_count=active_loans_count,
                past_late_rate=past_late_rate,
                book_stock_ratio=book_stock_ratio,
                is_exam_month=is_exam_month,
                overdue_days=overdue_days
            )

            data["fine_amount"] = fine_amount
            data["overdue_days"] = overdue_days
            data["risk_score"] = risk_score
            data["risk_level"] = risk_level
            records.append(data)

        return jsonify(records)

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to fetch admin records: {str(e)}"}), 500


@app.route("/api/admin/checkout-return", methods=["POST"])
def return_book():
    """
    Admin book return / clearance:
    Accepts record_id and book_id, updates status to 'returned' in issued_records
    (so it no longer appears in active student records), and increments available_copies by 1 in books.
    """
    try:
        data = request.get_json(silent=True) or request.form.to_dict() or {}
        record_id = str(data.get("record_id", "")).strip()
        book_id = str(data.get("book_id", "")).strip()

        if not record_id:
            return jsonify({"success": False, "message": "record_id is required."}), 400

        record_ref = db.collection("issued_records").document(record_id)
        record_snap = record_ref.get()

        if not record_snap.exists:
            return jsonify({"success": False, "message": "Issued record not found."}), 404

        record_data = record_snap.to_dict()
        target_book_id = book_id or record_data.get("book_id")

        # Update record status to 'returned' and store return_date
        today_iso = date.today().isoformat()
        record_ref.update({
            "status": "returned",
            "return_date": today_iso,
            "returned_at": today_iso
        })

        # Increment available_copies in books
        if target_book_id:
            book_ref = db.collection("books").document(target_book_id)
            book_snap = book_ref.get()
            if book_snap.exists:
                b_data = book_snap.to_dict()
                curr_avail = int(b_data.get("available_copies", 0))
                total_copies = int(b_data.get("total_copies", curr_avail + 1))
                new_avail = min(curr_avail + 1, total_copies)
                book_ref.update({"available_copies": new_avail})

        return jsonify({
            "success": True,
            "message": "Book returned successfully and inventory updated.",
            "record_id": record_id
        })

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to return book: {str(e)}"}), 500


@app.route("/api/student/history/<email>", methods=["GET"])
def get_student_history(email):
    """
    Fetches all issued_records where student_email == email and status == 'returned'.
    """
    try:
        email = email.strip()
        records = []
        docs = db.collection("issued_records").where("student_email", "==", email).stream()

        for doc in docs:
            data = doc.to_dict()
            if data.get("status") == "returned":
                data["id"] = doc.id
                records.append(data)

        # Sort by return_date descending
        records.sort(
            key=lambda r: r.get("return_date") or r.get("returned_at") or r.get("issue_date") or "",
            reverse=True
        )

        return jsonify(records)

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to fetch student history: {str(e)}"}), 500


@app.route("/api/admin/demand-forecast", methods=["GET"])
def get_demand_forecast():
    """
    AI Inventory Procurement Forecast:
    Protected for admin role. Aggregates current Firestore books stock by category,
    predicts next month's expected borrows via demand_forecast_model.pkl, and computes:
    recommended_order = max(0, ceil(predicted_demand * 1.2) - current_total_copies).
    """
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Access denied: Administrator privileges required."}), 403

    try:
        artifact = get_demand_model()
        model = artifact.get("model") if artifact else None
        cat_encoded_map = artifact.get("category_to_encoded", {}) if artifact else {}
        canonical_categories = artifact.get("categories", ["Fiction", "History", "Cooking", "Reference", "Science"]) if artifact else ["Fiction", "History", "Cooking", "Reference", "Science"]

        # 1. Aggregate current stock by category from Firestore books collection
        category_stock = {
            cat: {"total_copies": 0, "available_copies": 0, "titles_count": 0}
            for cat in canonical_categories
        }

        books_docs = db.collection("books").stream()
        for doc in books_docs:
            b_data = doc.to_dict() or {}
            raw_cat = b_data.get("category") or ""
            norm_cat = map_book_category(raw_cat)
            if norm_cat not in category_stock:
                norm_cat = "Fiction"

            tot = int(b_data.get("total_copies", 0))
            avail = int(b_data.get("available_copies", 0))
            category_stock[norm_cat]["total_copies"] += tot
            category_stock[norm_cat]["available_copies"] += avail
            category_stock[norm_cat]["titles_count"] += 1

        # 2. Determine target next calendar month
        now = datetime.now()
        next_month = (now.month % 12) + 1
        is_exam = 1 if next_month in [4, 5, 11, 12] else 0

        # Category baseline circulation volumes
        category_base_lags = {
            "Fiction": (44.0, 42.0),
            "History": (28.0, 26.0),
            "Cooking": (22.0, 20.0),
            "Reference": (20.0, 18.0),
            "Science": (34.0, 32.0)
        }

        forecast_results = []

        for cat in canonical_categories:
            current_total = category_stock[cat]["total_copies"]
            current_avail = category_stock[cat]["available_copies"]
            titles_cnt = category_stock[cat]["titles_count"]
            cat_idx = cat_encoded_map.get(cat, 0)
            lag_1, lag_2 = category_base_lags.get(cat, (25.0, 25.0))

            # 3. Predict next month's expected demand
            if model is not None:
                try:
                    feat = np.array([[float(cat_idx), float(next_month), float(lag_1), float(lag_2), float(is_exam)]])
                    raw_pred = float(model.predict(feat)[0])
                    predicted_demand = round(max(5.0, raw_pred), 1)
                except Exception as pred_err:
                    print(f"[ML ERROR] Demand prediction failed for {cat}: {pred_err}")
                    predicted_demand = round(lag_1 * 1.05, 1)
            else:
                predicted_demand = round(lag_1 * (1.15 if is_exam else 1.0), 1)

            # 4. Compute recommended procurement order
            # Formula: recommended_order = max(0, ceil(predicted_demand * 1.2) - current_total_copies)
            buffer_target = math.ceil(predicted_demand * 1.2)
            recommended_order = max(0, buffer_target - current_total)

            forecast_results.append({
                "category": cat,
                "current_total_copies": current_total,
                "current_available_copies": current_avail,
                "titles_count": titles_cnt,
                "predicted_demand": predicted_demand,
                "recommended_order": recommended_order,
                "target_month": next_month,
                "target_month_name": date(2000, next_month, 1).strftime("%B")
            })

        return jsonify(forecast_results)

    except Exception as e:
        return jsonify({"success": False, "message": f"Failed to generate demand forecast: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
