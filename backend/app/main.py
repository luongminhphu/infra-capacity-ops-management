import asyncio
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from sqlalchemy.exc import IntegrityError, TimeoutError as SATimeoutError
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
import functools
import hashlib
import json
from html import escape
from typing import Dict

from .collectors.scheduler import scheduler_loop
from .config import get_settings, jwt_secret_problem
from .database import SessionLocal, engine, ensure_schema
from . import inbox, mcp_server, observability
from .routers import infra as infra_router
from .routers import admin, ai_admin, ai_data as ai_data_router, report_archive as report_archive_router, users_admin as users_admin_router, bom as bom_router, exports as exports_router, appconfig, entities, home, auth, sources as sources_router, backup, compliance, dashboard, data, export, imports, licensing, reports, settings as settings_router, retention as retention_router, config_backup as config_backup_router, sizing, spend, spend_admin, spend_capex, spend_contracts, spend_docs, spend_import, spend_plans, spend_payments, spend_proposals, spend_quotes, spend_renovations, spend_reports, vcenters
from .routers import dc_assets as dc_assets_router
from .routers import racks as racks_router
from .routers import cmdb as cmdb_router
from .routers import incidents as incidents_router
from .routers import baseline as baseline_router
from .routers import vcaccess as vcaccess_router
from .routers import lifecycle as lifecycle_router
from .routers import contention as contention_router
from .routers import dr as dr_router
from .routers import showback as showback_router
from .routers import solution as solution_router, sizing_scenarios as sizing_scenarios_router
from .routers import health_score as health_score_router
from .routers import monthly_report as monthly_report_router
from .routers import evidence as evidence_router
from .routers import iso as iso_router
from .routers import itsm as itsm_router
from .routers import hardware as hardware_router
from .routers import flex as flex_router
from .routers import correlation as correlation_router
from .routers import endpoint as endpoint_router
from .routers import agent_compliance as agent_compliance_router
from .routers import outage as outage_router
from .routers import prechange as prechange_router
from .routers import ransomware as ransomware_router
from .routers import rollout as rollout_router
from .routers import sla as sla_router
from .routers import owner_rules as owner_rules_router
from .routers import owner_portal as owner_portal_router
from .routers import reviews as reviews_router
from .routers import owners as owners_router
from .routers import api_catalog as api_catalog_router
from .routers import usage as usage_router
from .shared.errors import FieldError
from .config_backup.restore import RestoreError
from .spend import reminders as spend_reminders, service as spend_service
from .security import ensure_bootstrap_admin
from .shared.blobstore import BlobError, BlobNotFound, safe_error
from .shared.stored_text import InvalidStoredValue
from .shared.workers import tune_gc

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s [%(request_id)s]: %(message)s")
for _h in logging.getLogger().handlers:   # request id on every line (audit OBS-02); "-" outside a request
    _h.addFilter(observability.RequestIdLogFilter())
logger = logging.getLogger("vco.main")
observability.quiet_libraries()      # fontTools / WeasyPrint chatter would drown the app's own logs (review E1, E2)
observability.install(engine)

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

_scheduler_task = None


def check_startup_secrets(settings) -> None:
    """Refuse to start with a guessable JWT_SECRET (forged admin cookies, readable stored
    secrets); warn when SECRETS_KEY is unset (stored secrets then derive from JWT_SECRET)."""
    problem = jwt_secret_problem(settings.jwt_secret)
    if problem:
        logger.critical("Từ chối khởi động: JWT_SECRET không an toàn — đặt chuỗi ngẫu nhiên dài "
                        "(openssl rand -hex 32). / Refusing to start: %s.", problem)
        raise RuntimeError(f"Unsafe JWT_SECRET: {problem}. Set a long random value (openssl rand -hex 32).")
    if not settings.secure_cookies():
        logger.warning("Cookie phiên không có cờ Secure (COOKIE_SECURE=false và PUBLIC_URL không phải https): "
                       "chỉ chấp nhận khi chạy thử. / Session cookie is not Secure.")
    if not (settings.secrets_key or "").strip():
        logger.warning("Chưa đặt SECRETS_KEY: mật khẩu nguồn lưu trong DB đang mã hoá bằng khoá suy ra từ "
                       "JWT_SECRET. / SECRETS_KEY is not set; stored secrets use a key derived from JWT_SECRET.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    check_startup_secrets(settings)
    tune_gc(settings.gc_gen0_threshold)
    ensure_schema()

    from . import secrets_box
    secrets_box.rotate_at_startup()             # secrets saved with a previous key → SECRETS_KEY (no retyping)

    db = SessionLocal()
    try:
        ensure_bootstrap_admin(db)
        spend_service.ensure_defaults(db)
    except IntegrityError:          # another pod created the same defaults a moment ago
        db.rollback()
    finally:
        db.close()

    global _scheduler_task
    reminder_task = None
    if settings.enable_scheduler:
        _scheduler_task = asyncio.create_task(scheduler_loop(settings))
        # Daily expiry reminders of the Chi phí & Hợp đồng module (own loop: polling interval is unrelated).
        reminder_task = asyncio.create_task(spend_reminders.reminder_loop())
        logger.info("Background vCenter/NetBackup poll scheduler started (interval=%s min)", settings.poll_interval_minutes)
    else:
        logger.info("Background scheduler disabled (ENABLE_SCHEDULER=false)")

    flush_task = asyncio.create_task(observability.flush_loop())
    from . import leader
    # One pod runs the background jobs. Only pods that run them stand for election: a web-only pod
    # (ENABLE_SCHEDULER=false, k8s Deployment ico-app) must never hold the lock the worker needs.
    leader_task = asyncio.create_task(leader.leader_loop()) if settings.enable_scheduler else None

    yield

    if leader_task:
        leader_task.cancel()
        await asyncio.to_thread(leader.release)                # hand over at once on a rolling update
    flush_task.cancel()
    if reminder_task:
        reminder_task.cancel()
    if _scheduler_task:
        _scheduler_task.cancel()
    observability.flush(force_all_buckets=True)


# No public Swagger / ReDoc / schema: admins read the API through /api/admin/api-catalog and /api/admin/openapi.json.
app = FastAPI(title="Infra Capacity Ops Management API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(FieldError)
async def _field_error(request: Request, exc: FieldError):
    """A form box the server refused: 400 with a Vietnamese `detail` (always a string) and, when one box is to blame, its API key in `field`."""
    body = {"detail": exc.detail}
    if exc.field:
        body["field"] = exc.field
    return JSONResponse(status_code=exc.status_code, content=body)


_PYDANTIC_VI = {
    "missing": "Thiếu trường {f}.", "int_parsing": "{f} phải là số nguyên.", "int_from_float": "{f} phải là số nguyên.",
    "float_parsing": "{f} phải là số.", "decimal_parsing": "{f} phải là số.", "bool_parsing": "{f} phải là đúng hoặc sai.",
    "date_parsing": "{f} phải là ngày dạng YYYY-MM-DD.", "date_from_datetime_parsing": "{f} phải là ngày dạng YYYY-MM-DD.",
    "datetime_parsing": "{f} phải là ngày giờ hợp lệ.", "string_type": "{f} phải là chuỗi chữ.", "list_type": "{f} phải là danh sách.",
    "dict_type": "{f} phải là một đối tượng.", "json_invalid": "Nội dung gửi lên không phải JSON hợp lệ.",
    "string_too_long": "{f} quá dài (tối đa {max_length} ký tự).", "string_too_short": "{f} quá ngắn (tối thiểu {min_length} ký tự).",
    "greater_than": "{f} phải lớn hơn {gt}.", "greater_than_equal": "{f} không được nhỏ hơn {ge}.",
    "less_than": "{f} phải nhỏ hơn {lt}.", "less_than_equal": "{f} không được lớn hơn {le}.",
    "too_short": "{f} cần ít nhất {min_length} phần tử.", "too_long": "{f} tối đa {max_length} phần tử.",
    "string_pattern_mismatch": "{f} không đúng định dạng.", "literal_error": "{f} không thuộc giá trị cho phép.",
    "enum": "{f} không thuộc giá trị cho phép.",
}


_FIELD_RE = re.compile(r"[A-Za-z_]\w{0,63}")


@app.exception_handler(RequestValidationError)
async def _request_invalid(request: Request, exc: RequestValidationError):
    """FastAPI's 422 in Vietnamese: `detail` names the first bad input, `field` is its name (last text part of `loc`), `errors` keeps the full list."""
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = list(first.get("loc", ()))
    rest = loc[1:] if loc and loc[0] in ("body", "query", "path", "header", "cookie") else loc
    # only a plain, single-level name of ours: a key the client sent (Dict bodies) or a nested path never comes back as `field`
    field = rest[0] if len(rest) == 1 and isinstance(rest[0], str) and _FIELD_RE.fullmatch(rest[0]) else None
    ctx = first.get("ctx") or {}
    if first.get("type") == "value_error":         # our own validators already speak Vietnamese
        msg = str(first.get("msg", "")).removeprefix("Value error, ")[:200] or "Dữ liệu không hợp lệ."
    else:
        tpl = _PYDANTIC_VI.get(first.get("type", ""), "{f} không hợp lệ.")
        try:
            msg = tpl.format(f=field or "Dữ liệu", **{k: v for k, v in ctx.items() if isinstance(v, (int, float, str)) and k != "f"})
        except Exception:
            msg = f"{field or 'Dữ liệu'} không hợp lệ."
    body = {"detail": msg, "errors": jsonable_encoder(errors, exclude={"input", "ctx", "url"})}
    if field:
        body["field"] = field
    return JSONResponse(status_code=422, content=body)


@app.exception_handler(InvalidStoredValue)
async def _invalid_stored_value(request: Request, exc: InvalidStoredValue):
    """SCH-10: a JSON / CSV text column got a value of the wrong shape — refuse with 422, nothing saved."""
    logger.warning("Rejected write on %s %s: %s", request.method, request.url.path, exc.label)
    return JSONResponse(status_code=422, content={"detail": exc.message})


@app.exception_handler(SATimeoutError)
async def _db_busy(request: Request, exc: SATimeoutError):
    """Every pooled DB connection is in use: a short 503 the browser can retry, instead of a 500 after 30 s."""
    logger.warning("DB pool exhausted on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=503, headers={"Retry-After": "2"},
                        content={"detail": "Hệ thống đang bận, thử lại sau vài giây."})


@app.exception_handler(RestoreError)
async def _restore_error(request: Request, exc: RestoreError):
    """A configuration file / restore step refused: the status and Vietnamese message the step chose."""
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


@app.exception_handler(BlobError)
async def _blob_error(request: Request, exc: BlobError):
    """A file the route needs cannot be read from the store: 404 when the object is gone, else 503 (store down / altered)."""
    return JSONResponse(status_code=404 if isinstance(exc, BlobNotFound) else 503, content={"detail": safe_error(exc)})

settings = get_settings()


def cors_options(origins):
    """CORS kwargs. Same-origin frontend needs none; a wildcard never goes with credentials
    (Starlette would echo any Origin with Allow-Credentials, exposing the session cookie)."""
    allow_credentials = True
    if "*" in origins:
        logger.warning("CORS_ORIGINS='*': tắt allow_credentials — hãy khai báo danh sách origin cụ thể. "
                       "/ Wildcard CORS origin configured; credentials disabled.")
        allow_credentials = False
    return {"allow_origins": origins, "allow_credentials": allow_credentials,
            "allow_methods": ["*"], "allow_headers": ["*"]}


_cors_origins = settings.cors_origin_list()
if _cors_origins:
    app.add_middleware(CORSMiddleware, **cors_options(_cors_origins))

app.include_router(auth.router)
app.include_router(vcenters.router)
app.include_router(dashboard.router)
app.include_router(data.router)
app.include_router(compliance.router)
app.include_router(imports.router)
app.include_router(export.router)
app.include_router(reports.router)
app.include_router(settings_router.router)
app.include_router(sizing_scenarios_router.router)
app.include_router(sizing.router)
app.include_router(licensing.router)
app.include_router(licensing.license_router)
app.include_router(backup.router)
app.include_router(admin.router)
app.include_router(retention_router.router)
app.include_router(config_backup_router.router)
app.include_router(appconfig.router)
app.include_router(sources_router.router)
app.include_router(sources_router.status_router)
app.include_router(spend.router)
app.include_router(spend_admin.router)
app.include_router(spend_capex.router)
app.include_router(spend_plans.router)
app.include_router(spend_import.router)
app.include_router(spend_reports.router)
app.include_router(spend_contracts.router)
app.include_router(spend_proposals.router)
app.include_router(spend_payments.router)
app.include_router(spend_docs.router)
app.include_router(spend_quotes.router)
app.include_router(spend_renovations.router)
app.include_router(home.router)
app.include_router(usage_router.router)
app.include_router(infra_router.router)
app.include_router(entities.router)
app.include_router(ai_admin.router)
app.include_router(ai_data_router.router)
app.include_router(report_archive_router.router)
app.include_router(users_admin_router.router)
app.include_router(bom_router.router)
app.include_router(solution_router.router)
app.include_router(dc_assets_router.router)
app.include_router(racks_router.router)
app.include_router(cmdb_router.router)
app.include_router(incidents_router.router)
app.include_router(baseline_router.router)
app.include_router(vcaccess_router.router)
app.include_router(lifecycle_router.router)
app.include_router(contention_router.router)
app.include_router(dr_router.router)
app.include_router(showback_router.router)
app.include_router(health_score_router.router)
app.include_router(monthly_report_router.router)
app.include_router(evidence_router.router)
app.include_router(iso_router.router)
app.include_router(incidents_router.changes_router)
app.include_router(itsm_router.router)
app.include_router(hardware_router.router)
app.include_router(flex_router.router)
app.include_router(correlation_router.router)
app.include_router(endpoint_router.router)
app.include_router(agent_compliance_router.router)
app.include_router(sla_router.router)
app.include_router(outage_router.router)
app.include_router(prechange_router.router)
app.include_router(ransomware_router.router)
app.include_router(rollout_router.router)
app.include_router(owner_rules_router.router)      # before owners: /api/systems/rules is not /{id}
app.include_router(owners_router.router)
app.include_router(owner_portal_router.router)
app.include_router(reviews_router.router)
app.include_router(exports_router.router)
app.include_router(api_catalog_router.router)
app.include_router(mcp_server.router)
# Outermost: measures every /api and /mcp request (route template, latency, DB time).
app.add_middleware(observability.TimingMiddleware)
from .report_archive import ArchiveMiddleware  # noqa: E402
app.add_middleware(ArchiveMiddleware)
# Compress JSON / HTML / JS / CSS above 1 KB (audit API-01: /data/latest 150 KB -> 15 KB).
# Inside the archive middleware's caller chain so archived PDFs are stored uncompressed.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
from .http_guard import BodyLimitMiddleware, SecurityHeadersMiddleware  # noqa: E402
# Added last = outermost: oversize bodies are refused before any route reads them, and every
# response (API, static, errors) carries the security headers.
app.add_middleware(SecurityHeadersMiddleware, https=lambda: get_settings().secure_cookies())
app.add_middleware(BodyLimitMiddleware, max_bytes=lambda: max(1, get_settings().max_request_mb) * 1024 * 1024)


@app.get("/api/health", tags=["health"], summary="Kiểm tra tiến trình còn sống")
async def health():
    """Liveness: the process answers. No I/O and `async` (not the threadpool), so a busy
    threadpool or a database outage never gets the pod restarted."""
    return {"status": "ok", "app": "Infra Capacity Ops Management"}


@app.get("/api/health/ready", tags=["health"], summary="Kiểm tra sẵn sàng: cơ sở dữ liệu và bộ lập lịch")
def health_ready():
    """Readiness: the database answers SELECT 1 and, when the scheduler is on and
    READINESS_REQUIRE_SCHEDULER is true (default), its loop ticked recently. The scheduler state is
    always reported; with READINESS_REQUIRE_SCHEDULER=false it is informational only (`required`:
    false), so with several replicas one pod's stale loop never takes it out of the Service
    (audit BEQ-01). 503 with a short reason otherwise (no hostnames, no error text)."""
    from sqlalchemy import text
    from .collectors.scheduler import heartbeat_status

    checks = {}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = {"ok": True}
    except Exception as exc:  # noqa: BLE001 — reported as not ready; detail goes to the log only
        logger.warning("Readiness: database check failed (%s)", type(exc).__name__, exc_info=True)
        checks["database"] = {"ok": False, "reason": "database_unavailable"}
    s = get_settings()
    if s.enable_scheduler:
        hb = heartbeat_status(s)
        if _scheduler_task is not None and _scheduler_task.done():
            hb = {**hb, "ok": False, "reason": "scheduler_stopped"}
        checks["scheduler"] = hb
    else:
        checks["scheduler"] = {"ok": True, "disabled": True}
    require_scheduler = bool(s.readiness_require_scheduler)
    checks["scheduler"] = {**checks["scheduler"], "required": require_scheduler}
    gating = {k: c for k, c in checks.items() if k != "scheduler" or require_scheduler}
    ready = all(c["ok"] for c in gating.values())
    if not ready:
        logger.warning("Readiness failed: %s", ", ".join(f"{k}={c.get('reason')}" for k, c in gating.items() if not c["ok"]))
    elif not checks["scheduler"]["ok"]:
        logger.warning("Readiness: scheduler not healthy (%s), not gating readiness", checks["scheduler"].get("reason"))
    return JSONResponse({"status": "ok" if ready else "not_ready", "checks": checks}, status_code=200 if ready else 503)


@functools.lru_cache(maxsize=1)
def _asset_hashes() -> Dict[str, str]:
    """{"js/core.js": content fingerprint} of the frontend's JS / CSS. Pages load `js/core.js?h=<fingerprint>`, so after a
    release the browser fetches only the files that changed. The files only change with a new image: read once per process."""
    files = [f for pat in ("js/**/*.js", "css/*.css", "vendor/*.js") for f in FRONTEND_DIR.glob(pat)]
    return {f.relative_to(FRONTEND_DIR).as_posix(): hashlib.sha1(f.read_bytes()).hexdigest()[:10] for f in sorted(files)}


@app.middleware("http")
async def _inbox_after_spend_write(request: Request, call_next):
    """Any successful write of the Chi phí modules changes what the Inbox and the menu badges count (one place, no audit)."""
    response = await call_next(request)
    if (request.method not in ("GET", "HEAD", "OPTIONS") and response.status_code < 400
            and request.url.path.startswith(("/api/spend", "/api/doc-bundles"))):
        await run_in_threadpool(inbox.invalidate)
    return response


@app.middleware("http")
async def _static_no_cache(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if not path.startswith("/api/"):
        # A URL carrying the fingerprint of the file served here (?h=) or a vendored file (version in its path) never
        # changes: the browser keeps it a year without asking again (~60 revalidations less per page load). The rest
        # (index.html, a fingerprint of another release while two pods run side by side…) is revalidated every time
        # (ETag keeps that cheap), so a deploy shows at once.
        mark = request.query_params.get("h")
        immutable = response.status_code == 200 and (path.startswith("/vendor/") or
                                                     (mark is not None and mark == _asset_hashes().get(path[1:])))
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if immutable else "no-cache"
    return response


if FRONTEND_DIR.exists():
    _INDEX_FILE = FRONTEND_DIR / "index.html"

    @functools.lru_cache(maxsize=1)
    def _index_page() -> str:
        """index.html with each `?v=__ASSET_V__` replaced by the fingerprint of that file; modules loaded later
        (routes.js uiRequire) read theirs from the data-hashes of the routes.js tag."""
        hashes = _asset_hashes()
        html = re.sub(r'([\w./-]+)\?v=__ASSET_V__', lambda m: f"{m[1]}?h={hashes[m[1]]}", _INDEX_FILE.read_text(encoding="utf-8"))
        later = json.dumps({f: h for f, h in hashes.items() if f"{f}?h=" not in html}, separators=(",", ":"))
        return html.replace('<script src="js/routes.js?', f'<script data-hashes="{escape(later)}" src="js/routes.js?', 1)

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    def index_html():
        return HTMLResponse(_index_page(), headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
