import os
import pandas as pd
import numpy as np
import joblib
from xgboost import XGBRegressor
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.metrics import mean_absolute_error, r2_score, accuracy_score
import database

def train_and_save_model():
    print("Fetching training data from database...")
    df = database.fetch_training_data()
    print(f"Data fetched successfully: {len(df)} completed set rows.")
    
    if len(df) == 0:
        print("Error: No training data found in database. Exiting.")
        return
        
    # Ensure set_end_date is datetime and sort chronologically
    df['set_end_date'] = pd.to_datetime(df['set_end_date'])
    df = df.sort_values('set_end_date').reset_index(drop=True)
    
    # Target and Features
    target_col = 'weaving_pts_per_100m'
    
    # Feature columns defined by spec
    num_features = [
        'picks_per_inch', 'beam_length', 'total_ends', 'contraction',
        'avg_eff', 'eff_deviation', 'avg_rpm', 'rpm_deviation', 'total_runtime', 'days_running',
        'warp_break_count', 'warp_break_duration', 'warp_mending',
        'weft_break_count', 'weft_break_duration', 'weft_mending',
        'ln_count', 'ln_duration', 'os_count', 'os_duration', 'po_count', 'po_duration',
        'lng1_count', 'lng1_duration', 'lng2_count', 'lng2_duration',
        'lng3_count', 'lng3_duration', 'lng4_count', 'lng4_duration',
        'lng5_count', 'lng5_duration', 'lng6_count', 'lng6_duration',
        'lng7_count', 'lng7_duration',
        'article_loom_times_run', 'article_loom_hist_avg_pts', 'article_loom_pct_grade_b'
    ]
    
    cat_features = ['article_no']
    
    all_features = num_features + cat_features
    
    X = df[all_features]
    y = df[target_col]
    
    # Time-based split (70% train -> 15% val -> 15% test)
    n_samples = len(df)
    train_end = int(n_samples * 0.70)
    val_end = int(n_samples * 0.85)
    
    X_train, y_train = X.iloc[:train_end], y.iloc[:train_end]
    X_val, y_val = X.iloc[train_end:val_end], y.iloc[train_end:val_end]
    X_test, y_test = X.iloc[val_end:], y.iloc[val_end:]
    
    print(f"Split sizes - Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")
    
    # Preprocessing Pipeline
    numeric_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='median'))
    ])
    
    categorical_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='most_frequent')),
        ('onehot', OneHotEncoder(handle_unknown='ignore', sparse_output=False))
    ])
    
    preprocessor = ColumnTransformer(
        transformers=[
            ('num', numeric_transformer, num_features),
            ('cat', categorical_transformer, cat_features)
        ])
    
    # Model pipeline
    pipeline = Pipeline(steps=[
        ('preprocessor', preprocessor),
        ('regressor', XGBRegressor(
            random_state=42,
            n_estimators=150,
            learning_rate=0.08,
            max_depth=6,
            subsample=0.8,
            colsample_bytree=0.8
        ))
    ])
    
    print("Training XGBoost Regressor model...")
    pipeline.fit(X_train, y_train)
    
    # Evaluation
    print("\nEvaluating model performance...")
    
    # Helper to calculate classification metrics
    def classify_grade(points):
        return np.where(points <= 0.10, 'A', 'B')
    
    # 1. Validation set performance
    y_val_pred = pipeline.predict(X_val)
    val_mae = mean_absolute_error(y_val, y_val_pred)
    val_r2 = r2_score(y_val, y_val_pred)
    val_acc = accuracy_score(classify_grade(y_val), classify_grade(y_val_pred))
    
    # 2. Test set performance
    y_test_pred = pipeline.predict(X_test)
    test_mae = mean_absolute_error(y_test, y_test_pred)
    test_r2 = r2_score(y_test, y_test_pred)
    test_acc = accuracy_score(classify_grade(y_test), classify_grade(y_test_pred))
    
    print(f"\n--- Validation Set Performance ---")
    print(f"MAE: {val_mae:.4f} defect rate (e.g. {val_mae*100:.2f}%)")
    print(f"R2 Score: {val_r2:.4f}")
    print(f"Grade B Warning Classification Accuracy: {val_acc*100:.2f}%")
    
    print(f"\n--- Test Set (Unseen Chronological) Performance ---")
    print(f"MAE: {test_mae:.4f} defect rate (e.g. {test_mae*100:.2f}%)")
    print(f"R2 Score: {test_r2:.4f}")
    print(f"Grade B Warning Classification Accuracy: {test_acc*100:.2f}%")
    
    # Print targets evaluation
    print("\n--- Target Evaluation Check ---")
    print(f"Test MAE < 0.10 (Acceptable)? {'YES' if test_mae < 0.10 else 'NO'}")
    print(f"Test MAE < 0.05 (Excellent)? {'YES' if test_mae < 0.05 else 'NO'}")
    print(f"Test Accuracy > 85%? {'YES' if test_acc > 0.85 else 'NO'}")
    print(f"Test R2 > 0.70? {'YES' if test_r2 > 0.70 else 'NO'}")
    
    # Save the pipeline
    model_path = os.path.join(os.path.dirname(__file__), 'antigravity_model.joblib')
    print(f"\nSaving model pipeline to {model_path}...")
    joblib.dump(pipeline, model_path)
    print("Model saved successfully!")

if __name__ == "__main__":
    train_and_save_model()
