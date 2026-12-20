"""
Jarvis OS — FastAPI Application.

Main application entry point with CORS, lifecycle hooks,
and all API routes mounted. Also serves the built frontend.
"""

from __future__ import annotations

import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from jarvis.automation.reminders import run_worker
from jarvis.brain.jarvis_brain import JarvisBrain
from jarvis.personal.proactive import run_personal_jobs
from jarvis.server.auth import (
    WS_AUDIENCES,
    authentication_required,
    browser_origins,
    consume_websocket_ticket_principal,
    get_current_principal,
    issue_websocket_ticket,
    origin_allowed,
    resolve_principal_from_connection,
    secret_is_configured,
)
from jarvis.server.dependencies import set_brain
from jarvis.server.routes import (
    agents,
    analytics,
    chat,
    companion,
    desktop,
    developer,
    graph,
    health,
    hud,
    knowledge,
    memory,
    multimodal,
    oauth,
    observability,
    personal,
    plugins,
    presence,
    reminders,
    research,
    settings,
    support,
    telegram,
    tools,
    trust,
    updates,
    vision,
    voice,
    whatsapp,
    workflows,
)
from jarvis.server.routes import (
    auth as auth_routes,
)
from jarvis.server.routes import (
    automation as automation_routes,
)
from jarvis.server.routes import (
    models as model_routes,
)

load_dotenv(".env")
logger = structlog.get_logger(__name__)

# Path to the built frontend
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle for the FastAPI server."""
    from jarvis.config.settings import get_settings

    if authentication_required() and not secret_is_configured(get_settings().server.secret_key):
        raise RuntimeError("Configure JARVIS_SECRET_KEY before starting authenticated Jarvis")
    async with (
        reminders.reminder_lifespan(app) as worker,
        runtime_lifespan(),
        run_worker(worker),
        run_personal_jobs(),
    ):
        yield


@asynccontextmanager
async def runtime_lifespan():
    logger.info("server.starting")

    from jarvis.config.settings import get_settings as _get_settings

    _srv = _get_settings().server
    _auto_migrate = os.getenv("JARVIS_AUTO_MIGRATE", "").strip().lower()
    if _auto_migrate in ("true", "1", "yes") or (
        not _auto_migrate and _srv.deployment_profile == "local_dev"
    ):
        from jarvis.database.migrations import run_migrations

        await run_migrations()
    else:
        logger.info(
            "server.auto_migrate_disabled",
            profile=_srv.deployment_profile,
            hint="Set JARVIS_AUTO_MIGRATE=true for a controlled migration after backup.",
        )

    if secret_is_configured(_srv.secret_key) or not authentication_required():
        await auth_routes.reserve_local_owner()

    brain = JarvisBrain()
    await brain.initialize()
    set_brain(brain)

    from jarvis.notifications.router import setup_notifications

    setup_notifications()

    # Only start installed bridges. Packaged API deployments may run them separately.
    import asyncio
    import subprocess

    base_dir = Path(__file__).resolve().parent.parent
    whatsapp_dir = base_dir / "whatsapp-bridge"
    telegram_dir = base_dir / "telegram-bridge"

    whatsapp_proc = None
    telegram_proc = None

    start_bridges = os.getenv("JARVIS_START_BRIDGES", "auto").lower() in {
        "auto",
        "1",
        "true",
        "yes",
    }
    if (
        start_bridges
        and (whatsapp_dir / "index.js").is_file()
        and (whatsapp_dir / "node_modules").is_dir()
    ):
        logger.info("Starting WhatsApp bridge...")
        try:
            whatsapp_proc = subprocess.Popen(
                ["node", "index.js"],
                cwd=str(whatsapp_dir),
            )
        except Exception as e:
            logger.error("Failed to start WhatsApp bridge", error=str(e))

    if (
        start_bridges
        and (telegram_dir / "index.js").is_file()
        and (telegram_dir / "node_modules").is_dir()
    ):
        logger.info("Starting Telegram bridge...")
        try:
            telegram_proc = subprocess.Popen(
                ["node", "index.js"],
                cwd=str(telegram_dir),
            )
        except Exception as e:
            logger.error("Failed to start Telegram bridge", error=str(e))

    from jarvis.monitoring.daemon import get_system_monitor

    system_monitor = get_system_monitor(interval_seconds=60)
    await system_monitor.start()

    # Background wake word listener on PC if enabled
    wake_word_detector = None
    wake_word_task = None
    if os.getenv("JARVIS_ENABLE_WAKE_WORD", "false").lower() in ("true", "1", "yes"):
        try:
            from jarvis.voice.wake_word import WakeWordDetector

            wake_word_detector = WakeWordDetector()
            wake_word_task = asyncio.create_task(wake_word_detector.start())
            logger.info("server.wake_word_listener_active")
        except Exception as e:
            logger.warning("server.wake_word_startup_failed", error=str(e))

    logger.info("server.ready", docs="/docs")
    try:
        yield
    finally:
        if wake_word_detector:
            wake_word_detector.stop()
        if wake_word_task:
            wake_word_task.cancel()
            await asyncio.gather(wake_word_task, return_exceptions=True)
        await system_monitor.stop()
        for proc in (whatsapp_proc, telegram_proc):
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    await asyncio.to_thread(proc.wait, timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    await asyncio.to_thread(proc.wait)
        await brain.shutdown()
        logger.info("server.stopped")


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

SESSION_SECRET = os.getenv("JARVIS_SECRET_KEY") or secrets.token_urlsafe(32)
_EXPENSIVE_REQUESTS: dict[tuple[str, str], list[float]] = {}
_EXPENSIVE_REQUEST_LIMIT = 30
_EXPENSIVE_REQUEST_WINDOW = 60.0


class WebSocketTicketRequest(BaseModel):
    audience: str


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    from jarvis.config.settings import get_settings

    server_cfg = get_settings().server
    expose_docs = bool(server_cfg.debug and server_cfg.deployment_profile == "local_dev")
    app = FastAPI(
        title="Jarvis OS",
        description="AI Operating System — API",
        version="0.2.0",
        lifespan=lifespan,
        docs_url="/docs" if expose_docs else None,
        redoc_url="/redoc" if expose_docs else None,
        openapi_url="/openapi.json" if expose_docs else None,
    )

    # CORS — allow the frontend (and any local dev tools)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=browser_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["WWW-Authenticate", "X-Correlation-ID"],
    )

    # Session Middleware is required for Authlib OAuth
    app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET)

    # --- Security Middleware ---

    @app.middleware("http")
    async def api_key_auth(request: Request, call_next):
        path = request.url.path
        correlation_id = (request.headers.get("x-correlation-id") or f"cor_{secrets.token_hex(8)}")[
            :64
        ]
        request.state.correlation_id = correlation_id

        if path.startswith("/api/") and not origin_allowed(request):
            return JSONResponse(status_code=403, content={"detail": "Browser origin not allowed"})

        if request.method == "POST" and (
            path.startswith("/api/voice/") or path.startswith("/api/vision/")
        ):
            from jarvis.server.limits import MAX_REQUEST_BYTES

            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    if int(content_length) > MAX_REQUEST_BYTES:
                        return JSONResponse(
                            status_code=413,
                            content={"detail": "Request body is too large"},
                        )
                except ValueError:
                    return JSONResponse(
                        status_code=400,
                        content={"detail": "Invalid Content-Length"},
                    )
            client_host = request.client.host if request.client else "unknown"
            rate_key = (client_host, path)
            now = time.monotonic()
            # Evict stale entries to prevent unbounded memory growth
            if len(_EXPENSIVE_REQUESTS) > 2048:
                for k in list(_EXPENSIVE_REQUESTS.keys()):
                    if not [
                        t for t in _EXPENSIVE_REQUESTS[k] if now - t < _EXPENSIVE_REQUEST_WINDOW
                    ]:
                        _EXPENSIVE_REQUESTS.pop(k, None)
            recent = [
                timestamp
                for timestamp in _EXPENSIVE_REQUESTS.get(rate_key, [])
                if now - timestamp < _EXPENSIVE_REQUEST_WINDOW
            ]
            if len(recent) >= _EXPENSIVE_REQUEST_LIMIT:
                return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
            recent.append(now)
            _EXPENSIVE_REQUESTS[rate_key] = recent

        # Allow CORS preflight requests
        if request.method == "OPTIONS":
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response

        # Only enforce auth on /api/ routes so SPA frontend routes can load
        if not path.startswith("/api/"):
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response

        # Reminder ingress authenticates its own narrowly scoped bridge credential.
        if path == reminders.INGRESS_PATH and request.method == "POST":
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response

        # Public readiness, auth handshake, OAuth callbacks, and update discovery
        public_paths = {
            "/api/health",
            "/api/health/live",
            "/api/health/ready",
            "/api/auth/login",
            "/api/auth/register",
            "/api/auth/refresh",
            "/api/auth/demo-login",
        }
        public_oauth_callback = path.startswith("/api/oauth/auth/")
        public_update_route = path.startswith("/api/updates")
        if path in public_paths or public_oauth_callback or public_update_route:
            # Opportunistically attach principal if caller supplied credentials (e.g. admin
            # registering a user)
            principal = await resolve_principal_from_connection(request)
            if principal is not None:
                request.state.principal = principal
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response

        if "token" in request.query_params:
            return JSONResponse(
                status_code=400,
                content={"detail": "Credentials must be sent in Authorization or X-API-Key header"},
            )

        if path == "/api/hud/events/stream" and (ticket := request.query_params.get("ticket")):
            from jarvis.server.auth import credential_active

            principal = consume_websocket_ticket_principal(ticket, path)
            if principal and not await credential_active(principal, path):
                principal = None
        else:
            principal = await resolve_principal_from_connection(request)
        if principal is None:
            return JSONResponse(
                status_code=403,
                content={"detail": "Invalid or missing credential"},
                headers={"WWW-Authenticate": "Bearer", "X-Correlation-ID": correlation_id},
            )
        request.state.principal = principal

        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    @app.post("/api/auth/ws-ticket")
    async def websocket_ticket(
        ticket_req: WebSocketTicketRequest,
        request: Request,
    ):
        """Create a one-use ticket for a browser WebSocket or SSE handshake."""
        if ticket_req.audience not in WS_AUDIENCES:
            raise HTTPException(400, "Unknown WebSocket audience")
        principal = await get_current_principal(request)
        return issue_websocket_ticket(ticket_req.audience, principal=principal)

    # Mount route modules
    app.include_router(auth_routes.router, prefix="/api", tags=["Auth"])
    app.include_router(chat.router, prefix="/api", tags=["Chat"])
    app.include_router(knowledge.router, prefix="/api", tags=["Universal Knowledge"])
    app.include_router(memory.router, prefix="/api", tags=["Memory"])
    app.include_router(graph.router, prefix="/api", tags=["Knowledge Graph"])
    app.include_router(model_routes.router, prefix="/api", tags=["Models"])
    app.include_router(personal.router, prefix="/api", tags=["Personal Assistant"])
    app.include_router(research.router, prefix="/api", tags=["Research Lab"])
    app.include_router(developer.router, prefix="/api", tags=["Developer Studio"])
    app.include_router(automation_routes.router, prefix="/api", tags=["Business Automation"])
    app.include_router(support.router, prefix="/api", tags=["Customer Operations"])
    app.include_router(analytics.router, prefix="/api", tags=["Analytics Studio"])
    app.include_router(multimodal.router, prefix="/api", tags=["Multimodal"])
    app.include_router(tools.router, prefix="/api", tags=["Tools"])
    app.include_router(trust.router, prefix="/api", tags=["Trust & Safety"])
    app.include_router(voice.router, prefix="/api", tags=["Voice"])
    app.include_router(presence.router, prefix="/api", tags=["Presence & Sentinel HUD"])
    app.include_router(vision.router, prefix="/api", tags=["Vision"])
    app.include_router(health.router, prefix="/api", tags=["Health"])
    app.include_router(hud.router, prefix="/api", tags=["HUD"])
    app.include_router(agents.router, prefix="/api", tags=["Agents"])
    app.include_router(workflows.router, prefix="/api", tags=["Workflows"])
    app.include_router(whatsapp.router, prefix="/api", tags=["WhatsApp"])
    app.include_router(telegram.router, prefix="/api", tags=["Telegram"])
    app.include_router(reminders.router, prefix="/api", tags=["Reminders"])
    app.include_router(companion.router, prefix="/api", tags=["Companion"])
    app.include_router(desktop.router, prefix="/api", tags=["Desktop Control"])
    app.include_router(oauth.router, prefix="/api/oauth", tags=["OAuth"])
    app.include_router(settings.router, prefix="/api/settings", tags=["Settings"])
    app.include_router(updates.router, prefix="/api", tags=["Updates"])
    app.include_router(plugins.router, prefix="/api", tags=["Plugins & Integrations"])
    app.include_router(observability.router, prefix="/api", tags=["Observability"])

    @app.get("/", tags=["Root"])
    async def root():
        if FRONTEND_DIST.is_dir():
            return FileResponse(str(FRONTEND_DIST / "index.html"))
        return {
            "name": "Jarvis OS",
            "version": "0.1.0",
            "status": "online",
            "docs": "/docs",
        }

    # ---------------------------------------------------------------
    # Serve the built frontend (dist/) for production
    # ---------------------------------------------------------------
    if FRONTEND_DIST.is_dir():
        logger.info("frontend.serving", path=str(FRONTEND_DIST))

        # Serve static assets
        app.mount(
            "/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="frontend_assets"
        )

        # Serve root-level static files (favicon.svg, robots.txt)
        @app.get("/favicon.svg", include_in_schema=False)
        async def favicon():
            return FileResponse(str(FRONTEND_DIST / "favicon.svg"))

        @app.get("/robots.txt", include_in_schema=False)
        async def robots():
            return FileResponse(str(FRONTEND_DIST / "robots.txt"))

        # SPA catch-all: any non-API, non-asset path → index.html
        @app.get("/{catchall:path}", include_in_schema=False)
        async def frontend_spa(catchall: str):
            # Don't interfere with API routes
            if (
                catchall.startswith("api/")
                or catchall.startswith("docs")
                or catchall.startswith("openapi")
            ):
                return JSONResponse(status_code=404, content={"detail": "Not found"})
            return FileResponse(str(FRONTEND_DIST / "index.html"))
    else:
        logger.warning(
            "frontend.not_found",
            path=str(FRONTEND_DIST),
            hint="Run 'cd jarvis/frontend && npm run build' to build the frontend.",
        )

    return app


# Default app instance for ``uvicorn jarvis.server.app:app``
app = create_app()
