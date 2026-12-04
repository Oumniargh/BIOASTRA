from fastapi import FastAPI

from app.routes import planner, status

app = FastAPI(title="BioAstra - anomaly detection API")
app.include_router(status.router)
app.include_router(planner.router)
app.include_router(planner.router, prefix="/api")     # the frontend calls /api/... (Vite proxies to :8000)


@app.get("/health")
def health_check():
    return {"ok": True}