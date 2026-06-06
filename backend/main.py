from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
import joblib
import numpy as np
import pandas as pd
import os

app = FastAPI(title="Antigravity 2.0 Core Predictive Engine")

# Allow CORS for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

model = None
MODEL_PATH = "antigravity_model.joblib"

class AllocationRequest(BaseModel):
    loom_no: str
    historical_stop_rate: float
    days_since_maintenance: int
    yarn_count: float
    sizing_stretch_pc: float
    target_mtr: float

@app.on_event("startup")
def load_model():
    global model
    if os.path.exists(MODEL_PATH):
        model = joblib.load(MODEL_PATH)
    else:
        print(f"Warning: {MODEL_PATH} not found. Please run train_model.py first.")

@app.get("/")
def read_root():
    return {"status": "online", "engine": "Antigravity 2.0"}

@app.post("/predict")
def predict_quality(payload: AllocationRequest):
    if model is None:
        raise HTTPException(status_code=503, detail="Model not loaded. Ensure antigravity_model.joblib exists.")
    
    try:
        # Construct input dataframe matching training feature order
        input_data = pd.DataFrame([{
            'LOOM_NO_RAW': float(payload.loom_no),
            'HISTORICAL_STOP_RATE': payload.historical_stop_rate,
            'DAYS_SINCE_MAINTENANCE': payload.days_since_maintenance,
            'YARN_COUNT_CAST': payload.yarn_count,
            'SIZING_STRETCH_PC': payload.sizing_stretch_pc,
            'MTR': payload.target_mtr
        }])

        # Execute model inference
        predicted_t_point = float(model.predict(input_data)[0])

        # Calculate standard normalized penalty score
        predicted_score_per_100m = (predicted_t_point * 100) / payload.target_mtr

        # Determine Grade Thresholds based on normalized score
        assigned_grade = "A" if predicted_score_per_100m <= 15.0 else "B"

        return {
            "predicted_total_points": round(predicted_t_point, 2),
            "normalized_score_per_100m": round(predicted_score_per_100m, 2),
            "predicted_fabric_grade": assigned_grade
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
