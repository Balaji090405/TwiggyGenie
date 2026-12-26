"""FastAPI application entrypoint for the Twiggy Commerce API and MCP Server."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import auth_router, profile_router
from app.api.cart import router as cart_router
from app.api.chat import router as chat_router
from app.api.eval import router as eval_router
from app.api.groups import router as groups_router
from app.api.health import router as health_router
from app.api.orders import router as orders_router
from app.api.recommendations import router as recommendations_router
from app.api.restaurants import router as restaurants_router
from app.config import PROJECT_ROOT, get_settings
from app.database import SessionLocal, init_db
from app.security.rate_limit import SlidingWindowRateLimiter
from app.services.dataset_importer import ensure_dataset_seeded_if_empty
from app.services.order_simulator import OrderLifecycleSimulator
from mcp_server import build_mcp_route, create_mcp_server

logger = logging.getLogger("twiggy.startup")


def create_app(
    *,
    initialize_db: bool = True,
    enable_simulator: bool | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance with /mcp mounted."""
    settings = get_settings()
    run_simulator = (
        settings.order_simulator_enabled
        if enable_simulator is None
        else enable_simulator
    )
    simulator = OrderLifecycleSimulator()
    mcp_server = create_mcp_server()
    mcp_route = build_mcp_route(mcp_server, path="/mcp")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if initialize_db:
            try:
                init_db()
                if settings.auto_import_dataset:
                    try:
                        with SessionLocal() as db:
                            seed_info = ensure_dataset_seeded_if_empty(db, PROJECT_ROOT / "dataset")
                            logger.info("Startup dataset check: %s", seed_info)
                    except Exception as exc:
                        logger.warning("Startup dataset auto-import skipped: %s", type(exc).__name__)
            except Exception as exc:
                logger.error("Startup DB initialization failed: %s", type(exc).__name__)
        if run_simulator:
            simulator.start()
        async with mcp_server.session_manager.run():
            try:
                yield
            finally:
                if run_simulator:
                    await simulator.stop()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Commerce API and Streamable HTTP MCP Server for Twiggy.",
        lifespan=lifespan,
    )

    @app.exception_handler(SQLAlchemyError)
    async def _handle_db_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("Database error during request: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"detail": "Database temporarily unavailable. Please retry shortly."},
        )

    allow_wildcard = "*" in settings.allowed_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_origin_regex=(
            None
            if allow_wildcard
            else r"^https://twiggy-?genie[a-z0-9-]*-dev-9aca\.vercel\.app$"
        ),
        allow_credentials=not allow_wildcard,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id"],
    )
    app.add_middleware(
        SlidingWindowRateLimiter,
        enabled=settings.rate_limit_enabled,
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(profile_router)
    app.include_router(eval_router)
    app.include_router(restaurants_router)
    app.include_router(cart_router)
    app.include_router(orders_router)
    app.include_router(chat_router)
    app.include_router(groups_router)
    app.include_router(recommendations_router)

    # Exact /mcp route (no 307 trailing-slash redirect) wrapped in JWT Bearer auth.
    app.router.routes.append(mcp_route)
    app.state.mcp_server = mcp_server

    @app.get("/", tags=["meta"], summary="API metadata")
    def read_root() -> dict[str, str]:
        return {
            "service": "twiggy-api",
            "version": settings.app_version,
            "health": "/health",
            "mcp": "/mcp",
            "docs": "/docs",
        }

    return app


app = create_app()
