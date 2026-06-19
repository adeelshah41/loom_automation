import os
import joblib
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

import database
import agent

# Load env variables
load_dotenv()

app = FastAPI(
    title="Antigravity 3.0 Agentic Engine",
    description="Agentic AI + RAG + XGBoost Loom Quality Prediction System"
)

# Enable CORS for the frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request schema for allocation planning
class AllocationRequest(BaseModel):
    loom_no: str
    set_no: str

@app.on_event("startup")
def startup_event():
    """Startup initialization of database and model loading."""
    print("FastAPI: Antigravity 3.0 starting up...")
    
    # Initialize DB (creates and seeds SQLite if real DB is not used)
    database.init_simulated_db()
    
    # Try to load model
    if os.path.exists(agent.MODEL_PATH):
        try:
            model = joblib.load(agent.MODEL_PATH)
            print("FastAPI: XGBoost model loaded successfully.")
        except Exception as e:
            print(f"FastAPI: Failed to load model from {agent.MODEL_PATH}: {e}")
    else:
        print(f"FastAPI Warning: Model file not found at {agent.MODEL_PATH}. Running in simulated fallback mode.")

@app.get("/")
def read_root():
    """Health check endpoint."""
    db_stats = database.get_db_statistics()
    return {
        "status": "online",
        "engine": "Antigravity 3.0",
        "database_type": db_stats.get("database_type", "Unknown")
    }

@app.get("/db-status")
def db_status():
    """Diagnostic database status endpoint."""
    try:
        stats = database.get_db_statistics()
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/active-options")
def active_options():
    """Returns lists of active looms and recent sets to populate form selectors."""
    try:
        options = database.get_active_sets_and_looms()
        return options
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/predict")
def predict_allocation(payload: AllocationRequest):
    """Runs the full LangGraph Agent quality forecasting workflow."""
    try:
        result = agent.run_agent(payload.loom_no, payload.set_no)
        if result.get("status") == "error":
            raise HTTPException(status_code=400, detail=result.get("errors", ["Unknown validation error"]))
        return result
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/predict/set/{set_no}")
def predict_set(set_no: str):
    """Batch forecasts all looms running a specific set."""
    try:
        looms_summary = database.get_set_looms_summary(set_no)
        if not looms_summary:
            return {"set_no": set_no, "config": None, "looms": []}
            
        # Get configuration from the first loom
        first_loom = looms_summary[0]["loom_id"]
        config = database.fetch_set_config(set_no, first_loom)
        
        # Batch predict for each loom
        looms_results = []
        for l in looms_summary:
            pred = agent.predict_allocation_fast(l["loom_id"], set_no)
            if pred.get("status") == "success":
                l["prediction"] = pred["prediction"]
            else:
                l["prediction"] = {
                    "weaving_pts_per_100m": 0.0,
                    "grade": "A",
                    "status": "success",
                    "confidence": "low",
                    "top_risk_factors": ["Failed to predict: " + ", ".join(pred.get("errors", []))]
                }
            looms_results.append(l)
            
        return {
            "set_no": set_no,
            "config": config,
            "looms": looms_results
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/predict/set/{set_no}/loom/{loom_id}/history")
def get_loom_set_history(set_no: str, loom_id: str):
    """Retrieves the daily performance timeline for a specific loom on a set."""
    try:
        daily_history = database.get_loom_set_daily_history(set_no, loom_id)
        return daily_history
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/predict/article/{article_no}")
def predict_article(article_no: str):
    """Batch forecasts and retrieves suitability metrics for all looms on a specific article."""
    try:
        ref_set_no = database.get_latest_set_for_article(article_no)
        config = None
        if ref_set_no:
            # Fetch config for reference set
            config = database.fetch_set_config(ref_set_no, "301") # Try any loom
            if not config:
                # Get the set summary to find a loom that actually ran it
                set_looms = database.get_set_looms_summary(ref_set_no)
                if set_looms:
                    config = database.fetch_set_config(ref_set_no, set_looms[0]["loom_id"])
                    
        if not config:
            config = {
                "article_no": article_no,
                "picks_per_inch": 90,
                "total_ends": 3000,
                "beam_length": 100.0,
                "contraction": 10.0,
                "beam_no": "P-SIMULATED"
            }
            
        looms_summary = database.get_article_looms_summary(article_no)
        looms_results = []
        
        # Batch predict for each loom
        for l in looms_summary:
            if ref_set_no:
                pred = agent.predict_allocation_fast(l["loom_id"], ref_set_no)
                if pred.get("status") == "success":
                    l["prediction"] = pred["prediction"]
                else:
                    l["prediction"] = {
                        "weaving_pts_per_100m": 0.0,
                        "grade": "A",
                        "status": "success",
                        "confidence": "low",
                        "top_risk_factors": ["Prediction failed: " + ", ".join(pred.get("errors", []))]
                    }
            else:
                # No reference set, mock a simple prediction
                l["prediction"] = {
                    "weaving_pts_per_100m": l["historical_avg_pts"] if l["historical_avg_pts"] > 0 else 0.05,
                    "grade": "A" if l["historical_avg_pts"] <= 0.10 else "B",
                    "status": "success" if l["historical_avg_pts"] <= 0.10 else "warning",
                    "confidence": "low",
                    "top_risk_factors": ["No active sets found for this article code."]
                }
            looms_results.append(l)
            
        return {
            "article_no": article_no,
            "ref_set_no": ref_set_no,
            "config": config,
            "looms": looms_results
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
