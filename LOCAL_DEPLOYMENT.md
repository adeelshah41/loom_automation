# Local Deployment Guide for Antigravity 2.0

This document outlines the steps to run the complete Antigravity 2.0 fullstack application (FastAPI Backend + Vite Frontend) on your local machine using Docker. 

By following these instructions, you will also be able to access the predictive dashboard from any other device connected to the same local area network (LAN/Wi-Fi).

---

## Prerequisites

Ensure you have the following installed on your machine:
1. **Docker Desktop** (Make sure the Docker daemon is running)
2. **Node.js** (Required to run the Vite frontend server)

---

## Step 1: Train the ML Model (Using Docker)

Before the backend can make predictions, it needs to generate the XGBoost model artifact (`antigravity_model.joblib`). We will use the container environment to train this model so you don't need Python installed locally.

Open your terminal in the `C:\Adeel\AiWeave` folder and run:
```bash
docker-compose run --rm --no-deps api python train_model.py
```

*What this does: It spins up a temporary container, runs the mock data generation and training script, saves the `.joblib` model into your local `/backend` folder, and then deletes the temporary container.*

---

## Step 2: Start the FastAPI Backend

Once the model is generated, spin up the backend API using Docker Compose:

```bash
docker-compose up -d --build --no-deps api
```

*What this does: It builds the `aiweave-api` image (if modified) and starts the container in the background (`-d`). The API will now securely listen on **http://localhost:8000**.*

> [!NOTE]
> If you wish to pull the heavy local LLM models and start the `ollama` container as well, simply remove the `--no-deps` flag: `docker-compose up -d`.

---

## Step 3: Start the Vite Frontend (Network Exposed)

The frontend is a lightweight Node.js/Vite application. It is pre-configured with a network proxy to securely route requests to your Docker backend.

1. Open a new terminal tab and navigate to the frontend folder:
   ```bash
   cd frontend
   ```
2. Install the necessary Node packages (only required the very first time):
   ```bash
   npm install
   ```
3. Start the development server:
   ```bash
   npm run dev
   ```

You will see an output similar to this:
```text
  VITE v8.0.16  ready in 1393 ms

  ➜  Local:   http://localhost:5173/
  ➜  Network: http://172.16.120.32:5173/
```

---

## Step 4: Accessing the Dashboard

### On Your PC:
Simply open your browser and navigate to:
**http://localhost:5173/**

### On Other Devices (Mobile / Another Laptop):
Ensure the device is connected to the same Wi-Fi or LAN network as your host PC. Then, navigate to the **Network** IP address provided in your terminal output (e.g., `http://172.16.120.32:5173/`).

> [!IMPORTANT]
> Behind the scenes, any request made to `/api/predict` from your phone or laptop is caught by Vite on your host PC, which securely proxies the request locally to `127.0.0.1:8000` (your Docker container). This bypasses complex CORS configurations and hardcoded IP restrictions!

---

## Stopping the Infrastructure

When you are done testing, you can cleanly stop the backend containers by running:
```bash
docker-compose down
```
To stop the frontend, simply click `CTRL+C` in the terminal tab running Vite.
