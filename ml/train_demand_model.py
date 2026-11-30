import os
import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "ml")
MODEL_PATH = os.path.join(MODEL_DIR, "demand_forecast_model.pkl")

CATEGORIES = ["Fiction", "History", "Cooking", "Reference", "Science"]
CATEGORY_ENCODED = {cat: idx for idx, cat in enumerate(CATEGORIES)}


def generate_circulation_data(n_months=36, random_state=42):
    """
    Generates 36 months of realistic category-level library circulation data across:
    [Fiction, History, Cooking, Reference, Science].

    Features:
      - category_encoded (int: 0 to 4)
      - month (int: 1 to 12)
      - lag_1_borrows (float: circulation volume in month t-1)
      - lag_2_borrows (float: circulation volume in month t-2)
      - is_exam_month (int: 1 if month in [4, 5, 11, 12], else 0)

    Target:
      - monthly_borrows (float: circulation volume in month t)
    """
    rng = np.random.RandomState(random_state)

    category_baselines = {
        "Fiction": 44.0,
        "History": 28.0,
        "Cooking": 22.0,
        "Reference": 20.0,
        "Science": 34.0
    }

    all_features = []
    all_targets = []

    for cat in CATEGORIES:
        cat_idx = CATEGORY_ENCODED[cat]
        base_demand = category_baselines[cat]

        # Generate continuous 36-month time series with auto-regressive and seasonal components
        series = []
        b_prev2 = base_demand * rng.uniform(0.9, 1.1)
        b_prev1 = base_demand * rng.uniform(0.9, 1.1)
        series.extend([b_prev2, b_prev1])

        for t in range(1, n_months + 1):
            cal_month = ((t - 1) % 12) + 1
            is_exam = 1 if cal_month in [4, 5, 11, 12] else 0

            # Seasonal lift
            season_lift = 0.0
            if is_exam:
                if cat in ["Science", "Reference"]:
                    season_lift = rng.uniform(8.0, 14.0)
                else:
                    season_lift = rng.uniform(-3.0, 2.0)
            elif cal_month in [6, 7, 12]:  # Vacation / holiday period
                if cat in ["Fiction", "Cooking"]:
                    season_lift = rng.uniform(6.0, 12.0)

            # Auto-regressive demand with noise
            noise = rng.normal(0.0, 2.5)
            curr_demand = max(5.0, 0.45 * series[-1] + 0.25 * series[-2] + 0.30 * base_demand + season_lift + noise)
            series.append(curr_demand)

            # Record feature tuple: [category_encoded, month, lag_1_borrows, lag_2_borrows, is_exam_month]
            all_features.append([
                cat_idx,
                cal_month,
                series[-2],  # lag 1
                series[-3],  # lag 2
                is_exam
            ])
            all_targets.append(curr_demand)

    X = np.array(all_features, dtype=float)
    y = np.array(all_targets, dtype=float)

    return X, y


def train_and_save_demand_model(model_path=MODEL_PATH):
    """
    Trains a RandomForestRegressor for library demand forecasting,
    evaluates validation MAE, and saves the model + category mapping artifact.
    """
    X, y = generate_circulation_data(n_months=36, random_state=42)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=6,
        min_samples_split=4,
        random_state=42
    )
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    mae = mean_absolute_error(y_test, y_pred)
    print(f"Validation MAE: {mae:.4f} borrows")

    artifact = {
        "model": model,
        "categories": CATEGORIES,
        "category_to_encoded": CATEGORY_ENCODED,
        "encoded_to_category": {v: k for k, v in CATEGORY_ENCODED.items()}
    }

    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    joblib.dump(artifact, model_path)
    print(f"Demand forecast model successfully saved to {model_path}")

    return artifact, mae


if __name__ == "__main__":
    train_and_save_demand_model()
