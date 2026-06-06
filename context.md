# Antigravity 2.0: Predictive Loom Quality & Fabric Defect Analytics
## Project Specification, Architecture & Docker Deployment Guide

This document serves as the core context, structural specification, and execution blueprint for **Antigravity 2.0**—an intelligence layer designed to predict textile fabric quality grades, forecast defect points, and analyze loom health prior to and during production.

---

## 1. Project Vision & Core Mechanics

The primary objective of Antigravity 2.0 is to evaluate historical loom performance combined with incoming warp beam configurations to predict final inspection metrics.

### The Inspection Ground Truth
Final fabric roll quality is determined via a manual inspection process where point penalties are assigned per roll based on observed defects.
* **Instance Structure:** Individual fabric rolls (`ROLL_NO`) span multiple rows in inspection records, where each row logs an isolated defect occurrence categorized by its process source (`PS`): `WEAVING`, `YARN`, `DYE/SIZE`, or `OTHER`.
* **The Target Metric:** Each defect is given a manual score (`POINTS`). The sum of these points yields the total points (`T_POINT`), which directly maps to the final fabric classification (`GRADE`, e.g., Grade A).
* **Objective:** Antigravity 2.0 will forecast these values *before* the beam runs on the loom, allowing data-driven allocation optimizations.

---

## 2. System Architecture & Boundaries

1. **Table Limitation:** The system relies on a maximum of **5 to 6 core database tables** inside the Oracle 23ai ecosystem.
2. **Strict Data Cast Normalization:** The input pipelines strictly normalize all numeric values at the database and data-frame levels (`8` and `08.00` must be mathematically identical).
3. **Hybrid Modeling Strategy:**
   * **Tabular ML Layer:** Gradient Boosting Regressors (XGBoost/LightGBM) tackle tabular predictions (`T_POINT` estimation).
   * **Local Explanation Layer:** A local LLM infrastructure (Ollama running DeepSeek-r1/Qwen) interprets model vectors into natural language floor-management alerts.

---

## 3. Local Docker Setup & Usage (Optimized for RTX 3090)

To ensure a seamless, reproducible environment for both your FastAPI backend and your local LLM explanation layer, containerization via Docker is recommended. Because you are utilizing an RTX 3090, the Ollama container must be configured to pass through your NVIDIA GPU.

### File 1: `Dockerfile` (For the FastAPI Backend)
Create this file in the root of your project directory. This builds the image for your predictive ML API.

```dockerfile
# Use an official Python runtime as a parent image
FROM python:3.10-slim

# Set the working directory
WORKDIR /app

# Copy requirement files and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Expose the port FastAPI runs on
EXPOSE 8000

# Command to run the application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### File 2: `docker-compose.yml` (For Local Full-Stack Orchestration)
This file orchestrates both your FastAPI backend and a local, GPU-accelerated Ollama instance.

```yaml
version: '3.8'

services:
  # 1. FastAPI Predictive Backend
  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - OLLAMA_HOST=http://ollama:11434
    volumes:
      - .:/app
    depends_on:
      - ollama

  # 2. Local Explanation Layer (Ollama GPU Container)
  ollama:
    image: ollama/ollama:latest
    ports:
      - "11434:11434"
    volumes:
      - ollama_data:/root/.ollama
    # GPU Pass-through for your RTX 3090
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

volumes:
  ollama_data:
```

### Docker Usage Commands
Open your terminal in the directory containing these files and execute the following:

1. **Start the Infrastructure:**
   ```bash
   docker-compose up -d --build
   ```
   *This builds your API container and pulls the official GPU-enabled Ollama image, running them both in the background.*

2. **Pull the Local LLM Model:**
   Once the containers are running, you need to pull your preferred model (e.g., DeepSeek-r1 or Qwen) into the Ollama container.
   ```bash
   docker exec -it <project_name>_ollama_1 ollama run qwen2.5:14b
   ```
   *(Replace `qwen2.5:14b` with your specific model of choice).*

3. **Check Logs:**
   ```bash
   docker-compose logs -f api
   ```

4. **Stop the Infrastructure:**
   ```bash
   docker-compose down
   ```

---

## 4. Implementation Phases

### Phase 1: Data Pipeline & Aggregation
* **Target Aggregation SQL (Oracle 23ai Optimized):**
  ```sql
  SELECT 
      D.ROLL_NO,
      D.MTR,
      D.T_POINT,
      D.GRADE,
      SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS WEAVING_POINTS,
      SUM(CASE WHEN A.PS = 'YARN' THEN B.POINTS ELSE 0 END) AS YARN_POINTS,
      SUM(CASE WHEN A.PS = 'DYE/SIZE' THEN B.POINTS ELSE 0 END) AS DYESIZE_POINTS,
      SUM(CASE WHEN A.PS = 'OTHER' THEN B.POINTS ELSE 0 END) AS OTHER_POINTS
  FROM DETAIL D
  JOIN DTL B ON D.DTR_CODE = B.DTR_CODE
  JOIN DEFECT_SETUP A ON A.DEF_CODE = B.DEF_CODE
  WHERE D.LOOM_NO = :target_loom_no 
    AND D.TR_DATE BETWEEN TO_DATE(:start_date, 'YYYY-MM-DD') AND TO_DATE(:end_date, 'YYYY-MM-DD')
  GROUP BY D.ROLL_NO, D.MTR, D.T_POINT, D.GRADE;
  ```

### Phase 2: Machine Learning Target Strategy
Train an `XGBoostRegressor` to predict the continuous value of `T_POINT`. 
* **Target Metric Regularization:** Standardize values to point metrics normalized by length:
  (Points per 100 Meters) = (T_POINT * 100) / MTR
* Save the artifact: `joblib.dump(trained_pipeline, 'antigravity_model.joblib')`

### Phase 3: Hugging Face & Vercel Deployment Note
While the Docker setup above is perfect for your local development and hardware (utilizing your local GPU), you can still deploy the *API container* to Hugging Face Spaces by pushing the `Dockerfile` to a space, and mapping a Vercel frontend to its public URL.
