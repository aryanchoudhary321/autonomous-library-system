import os
import joblib
import numpy as np
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "ml")
MODEL_PATH = os.path.join(MODEL_DIR, "overdue_risk_model.pkl")


def generate_synthetic_data(n_samples=1000, random_state=42):
    """
    Generates realistic synthetic library loan records with:
    Features:
      1. active_loans_count: int (1 to 3 active books currently held by student)
      2. past_late_rate: float in [0.0, 1.0] (historical ratio of past overdue returns)
      3. book_stock_ratio: float in [0.0, 1.0] (available_copies / total_copies)
      4. is_exam_month: int binary (1 during typical academic exam periods, else 0)
    Target:
      is_overdue: int binary (1 if loan becomes overdue, else 0)
    """
    rng = np.random.RandomState(random_state)

    # 1. active_loans_count: 1, 2, or 3
    active_loans_count = rng.choice([1, 2, 3], size=n_samples, p=[0.55, 0.30, 0.15])

    # 2. past_late_rate: Beta distribution skewed towards lower rates
    past_late_rate = np.clip(rng.beta(a=1.5, b=4.0, size=n_samples), 0.0, 1.0)

    # 3. book_stock_ratio: Uniform distribution between 0.1 and 1.0
    book_stock_ratio = np.clip(rng.uniform(0.1, 1.0, size=n_samples), 0.0, 1.0)

    # 4. is_exam_month: approx 25-30% of the school year months are exam periods
    is_exam_month = rng.choice([0, 1], size=n_samples, p=[0.75, 0.25])

    # Realistic log-odds formulation:
    # - Baseline intercept: -2.3
    # - Multiple active loans increase probability of delayed return
    # - Past late return habit strongly correlates with future delays
    # - Low available stock ratio (high demand/scarcity) increases retention
    # - Exam periods elevate likelihood of missed deadlines
    log_odds = (
        -2.3
        + 0.60 * (active_loans_count - 1)
        + 3.40 * past_late_rate
        + 1.20 * (1.0 - book_stock_ratio)
        + 0.85 * is_exam_month
        + rng.normal(0, 0.25, size=n_samples)
    )

    probabilities = 1.0 / (1.0 + np.exp(-log_odds))
    is_overdue = (rng.rand(n_samples) < probabilities).astype(int)

    X = np.column_stack([
        active_loans_count,
        past_late_rate,
        book_stock_ratio,
        is_exam_month
    ])
    y = is_overdue

    return X, y


def train_and_save_model(model_path=MODEL_PATH):
    """
    Trains a StandardScaler + LogisticRegression pipeline on synthetic data,
    computes validation ROC-AUC, and persists the trained artifact to disk.
    """
    X, y = generate_synthetic_data(n_samples=1000, random_state=42)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("classifier", LogisticRegression(random_state=42, C=1.0, max_iter=200))
    ])

    pipeline.fit(X_train, y_train)

    y_pred_proba = pipeline.predict_proba(X_test)[:, 1]
    roc_auc = roc_auc_score(y_test, y_pred_proba)
    print(f"Validation ROC-AUC: {roc_auc:.4f}")

    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    joblib.dump(pipeline, model_path)
    print(f"Model successfully saved to {model_path}")

    return pipeline, roc_auc


if __name__ == "__main__":
    train_and_save_model()
