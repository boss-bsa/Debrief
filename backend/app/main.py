from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.routers import upload, process, result


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Startup: ensure directories exist
    from app.config import UPLOAD_DIR, AUDIO_DIR, RESULT_DIR
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="Meeting Recap API",
    description="Upload meeting videos and get AI-powered structured recaps",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(upload.router, prefix="/api", tags=["Upload"])
app.include_router(process.router, prefix="/api", tags=["Process"])
app.include_router(result.router, prefix="/api", tags=["Result"])


@app.get("/")
async def root():
    return {"message": "Meeting Recap API is running", "version": "1.0.0"}


@app.get("/health")
async def health():
    return {"status": "healthy"}
