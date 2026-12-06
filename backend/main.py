from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.core.config import get_settings
from backend.core.database import close_db, init_db
from backend.core.state import session_manager
from backend.api.routes import health, resume, jobs, coverletter, interview, stream, pipeline, auth

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if await init_db():
        await session_manager.load_from_postgres()
    yield
    await close_db()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Multi-Agent Job Prep & Application Platform API",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route modules
app.include_router(health.router)
app.include_router(resume.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(coverletter.router, prefix="/api")
app.include_router(interview.router, prefix="/api")
app.include_router(stream.router, prefix="/api")
app.include_router(pipeline.router, prefix="/api")
app.include_router(auth.router, prefix="/api")

@app.get("/")
async def root():
    return {
        "message": "Welcome to AI Career Co-Pilot API",
        "version": settings.app_version,
        "docs": "/docs"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=settings.host, port=settings.port, reload=True)
