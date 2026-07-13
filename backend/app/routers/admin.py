"""Manual refresh, job status, auth endpoints, health check."""
from fastapi import APIRouter, Request, Response

from .. import auth, config
from ..models import LoginIn, RefreshIn
from ..services import scheduler as sched_service

router = APIRouter()


@router.post("/admin/refresh")
def refresh(body: RefreshIn, request: Request):
    jobs = ["quotes", "history", "holdings", "snapshot"] if body.what == "all" else [body.what]
    return [sched_service.run_job(j) for j in jobs]


@router.get("/admin/status")
def status(request: Request):
    from ..services import fundsdata

    out = sched_service.job_status(getattr(request.app.state, "scheduler", None))
    out["overrides"] = fundsdata.overrides_status()
    return out


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/auth/login")
def login(body: LoginIn, response: Response):
    if not auth.auth_enabled():
        return {"logged_in": True, "auth_required": False}
    if not auth.check_password(body.password):
        response.status_code = 401
        return {"logged_in": False, "detail": "wrong password"}
    response.set_cookie(
        config.SESSION_COOKIE,
        auth.make_session_cookie(),
        max_age=config.SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
    )
    return {"logged_in": True, "auth_required": True}


@router.get("/auth/status")
def auth_status(request: Request):
    required = auth.auth_enabled()
    logged_in = (not required) or auth.is_valid_session(
        request.cookies.get(config.SESSION_COOKIE)
    )
    return {"auth_required": required, "logged_in": logged_in}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(config.SESSION_COOKIE)
    return {"logged_in": False}
