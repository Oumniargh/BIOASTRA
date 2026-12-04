# app/main.py
from fastapi import FastAPI

from app.routes import status

app = FastAPI(title="BioAstra - anomaly detection API")
app.include_router(status.router)


@app.get("/health")
def health_check():
    return {"ok": True}