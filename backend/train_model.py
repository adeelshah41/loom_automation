import pandas as pd
import numpy as np
import joblib
from xgboost import XGBRegressor
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.compose import ColumnTransformer

def generate_mock_data(n_samples=1000):
    np.random.seed(42)
    
    # Mock parameters
    loom_no_raw = np.random.choice([640, 641, 642, 643], n_samples)
    historical_stop_rate = np.random.uniform(0.5, 5.0, n_samples)
    days_since_maintenance = np.random.randint(1, 180, n_samples)
    yarn_count_cast = np.random.choice([8.0, 10.0, 12.0, 20.0], n_samples)
    sizing_stretch_pc = np.random.uniform(0.5, 2.5, n_samples)
    target_mtr = np.random.uniform(100.0, 500.0, n_samples)
    
    # Target value depends somewhat linearly on some factors
    base_points = historical_stop_rate * 2.0 + (days_since_maintenance / 20.0)
    base_points += np.where(yarn_count_cast < 10, 5, 0) # lower count = more points
    base_points += np.random.normal(0, 2, n_samples) # random noise
    
    t_points = np.maximum(base_points, 0)
    
    # Calculate points per 100 meters
    points_per_100m = (t_points * 100) / target_mtr
    
    data = pd.DataFrame({
        'LOOM_NO_RAW': loom_no_raw,
        'HISTORICAL_STOP_RATE': historical_stop_rate,
        'DAYS_SINCE_MAINTENANCE': days_since_maintenance,
        'YARN_COUNT_CAST': yarn_count_cast,
        'SIZING_STRETCH_PC': sizing_stretch_pc,
        'MTR': target_mtr,
        'T_POINT': t_points,
        'POINTS_PER_100M': points_per_100m
    })
    
    return data

def train_and_save_model():
    print("Generating mock data...")
    df = generate_mock_data(2000)
    
    # Features mentioned in main.py
    features = [
        'LOOM_NO_RAW',
        'HISTORICAL_STOP_RATE',
        'DAYS_SINCE_MAINTENANCE',
        'YARN_COUNT_CAST',
        'SIZING_STRETCH_PC',
        'MTR'
    ]
    target = 'T_POINT' # We are predicting T_POINT
    
    X = df[features]
    y = df[target]
    
    # Preprocessing
    # Impute missing values with median for numeric
    numeric_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='median'))
    ])
    
    preprocessor = ColumnTransformer(
        transformers=[
            ('num', numeric_transformer, features)
        ])
    
    # Pipeline
    pipeline = Pipeline(steps=[
        ('preprocessor', preprocessor),
        ('regressor', XGBRegressor(random_state=42, n_estimators=100, learning_rate=0.1))
    ])
    
    print("Training XGBoost Regressor pipeline...")
    pipeline.fit(X, y)
    
    print("Evaluating model on training data...")
    score = pipeline.score(X, y)
    print(f"R^2 Score on Training: {score:.4f}")
    
    print("Saving model to antigravity_model.joblib...")
    joblib.dump(pipeline, 'antigravity_model.joblib')
    print("Done!")

if __name__ == "__main__":
    train_and_save_model()
