from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import engine
from .models import Base, Task
from .api import router
from sqlalchemy import update


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(update(Task).where(Task.status.in_(["planning", "researching", "verifying", "replanning", "reporting"])).values(status="paused"))
    yield
    await engine.dispose()


app = FastAPI(title="TechScout API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"code": "VALIDATION_ERROR", "message": "请求字段不合法", "retryable": False, "details": {"errors": jsonable_encoder(error.errors())}})


@app.exception_handler(HTTPException)
async def http_error(_: Request, error: HTTPException):
    return JSONResponse(status_code=error.status_code, content={"code": f"HTTP_{error.status_code}", "message": str(error.detail), "retryable": error.status_code >= 500, "details": {}})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
