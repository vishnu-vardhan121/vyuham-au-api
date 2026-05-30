from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.routers import auth, health, interview


def create_app() -> FastAPI:
    setup_logging()
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        description="AI interview and communication training API",
        version=settings.app_version,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_prefix = settings.api_prefix
    application.include_router(health.router, prefix=api_prefix)
    application.include_router(auth.router, prefix=api_prefix)
    application.include_router(interview.router, prefix=api_prefix)

    @application.get("/")
    def root():
        return {
            "service": "vyuham-ai-api",
            "docs": "/docs",
            "health": f"{api_prefix}/health",
        }

    return application


app = create_app()
