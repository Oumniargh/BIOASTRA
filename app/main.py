from app.routes import planner, status
# app/main.py
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.db import init_db
from app.routes import admin, auth, status


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()      # creates data/state/bioastra.db on the first start and fills it with the demo data
    yield


app = FastAPI(title="BioAstra - anomaly detection API", lifespan=lifespan)
app.include_router(status.router)
app.include_router(planner.router)
app.include_router(planner.router, prefix="/api")     # the frontend calls /api/... (Vite proxies to :8000)
app.include_router(auth.router)
app.include_router(admin.router)


@app.exception_handler(RequestValidationError)
async def readable_validation_errors(request: Request, exc: RequestValidationError):
    """The frontend shows `detail` as text, so send one readable sentence instead of FastAPI's list."""
    first = exc.errors()[0]
    field = ".".join(str(p) for p in first["loc"] if p != "body")
    return JSONResponse(status_code=422, content={"detail": f"{field}: {first['msg']}" if field else first["msg"]})


@app.get("/health")
def health_check():
    return {"ok": True}
