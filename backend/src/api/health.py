"""Endpoint health, readiness, dan liveness untuk pemantauan proses."""

import asyncio
import platform
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from config.settings import Settings, get_settings
from src.admin.auth import get_current_admin
from src.database import get_supabase_client
from src.services.ai_services import get_session_stats

router = APIRouter(prefix="/health", tags=["health"])


class HealthStatus(BaseModel):
    """Ringkasan kesehatan dasar aplikasi."""

    status: str
    timestamp: datetime
    version: str
    environment: str
    uptime_seconds: float


class DetailedHealthStatus(HealthStatus):
    """Kesehatan rinci: dependensi luar, sistem, dan sesi."""

    services: dict[str, Any]
    system: dict[str, Any]
    sessions: dict[str, Any]


HealthCheck = dict[str, Any]
HealthCheckFn = Callable[[], Awaitable[HealthCheck]]

_startup_time = time.time()


@router.get("/", response_model=HealthStatus)
async def basic_health_check(settings: Settings = Depends(get_settings)):
    """Kesehatan dasar aplikasi: status, versi, dan lama berjalan."""
    return HealthStatus(
        status="healthy",
        timestamp=datetime.now(timezone.utc),
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
        uptime_seconds=_uptime_seconds(),
    )


@router.get("/detailed", response_model=DetailedHealthStatus)
async def detailed_health_check(request: Request, settings: Settings = Depends(get_settings)):
    """Kesehatan rinci: periksa OpenAI dan Supabase, lalu rangkum dengan status lokal."""
    if settings.is_production():
        get_current_admin(request.headers.get("authorization"))

    openai_status, supabase_status = await asyncio.gather(
        _check_openai_health(settings), _check_supabase_health(settings)
    )

    services = {
        "openai": openai_status,
        "supabase": supabase_status,
        "telegram_bot": _telegram_health(settings),
    }
    overall_status = (
        "degraded" if any(_is_error_status(service) for service in services.values()) else "healthy"
    )

    return DetailedHealthStatus(
        status=overall_status,
        timestamp=datetime.now(timezone.utc),
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
        uptime_seconds=_uptime_seconds(),
        services=services,
        system={
            "python_version": platform.python_version(),
            "max_concurrent_requests": settings.MAX_CONCURRENT_REQUESTS,
            "rate_limit_per_day": settings.RATE_LIMIT_REQUESTS,
        },
        sessions=get_session_stats(),
    )


def _telegram_health(settings: Settings) -> HealthCheck:
    """Status konfigurasi bot Telegram."""
    return {"status": "configured" if settings.TELEGRAM_BOT_TOKEN else "not_configured"}


@router.get("/readiness")
async def readiness_check(settings: Settings = Depends(get_settings)):
    """Balas 503 bila dependensi penting (OpenAI/Supabase) tidak siap."""

    openai_status, supabase_status = await asyncio.gather(
        _check_openai_health(settings), _check_supabase_health(settings)
    )
    checks = {"openai": openai_status, "supabase": supabase_status}

    for service_name, status in checks.items():
        if _is_error_status(status):
            detail = f"Service {service_name} is not ready"
            if not settings.is_production():
                detail += f": {status.get('error', 'Unknown error')}"
            raise HTTPException(status_code=503, detail=detail)

    return {"status": "ready", "timestamp": datetime.now(timezone.utc)}


async def _check_openai_health(settings: Settings) -> HealthCheck:
    """Periksa API OpenAI memakai model generasi yang dikonfigurasi."""

    async def _ping() -> HealthCheck:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(**settings.get_openai_config())
        try:
            model = await client.models.retrieve(settings.llm_model)
            return {"model": model.id}
        finally:
            await client.close()

    return await _run_health_check(_ping)


async def _check_supabase_health(settings: Settings) -> HealthCheck:
    """Periksa Supabase tanpa memblokir event loop FastAPI."""

    async def _ping() -> HealthCheck:
        query = (
            get_supabase_client().table(settings.table_parent_chunks).select("parent_id").limit(1)
        )
        result = await asyncio.to_thread(query.execute)
        return {"healthy": True, "data": result.data}

    return await _run_health_check(_ping)


async def _run_health_check(check_fn: HealthCheckFn) -> HealthCheck:
    """Jalankan satu pemeriksaan dan kembalikan payload sukses/error yang konsisten."""
    try:
        started_at = time.perf_counter()
        extra_info = await check_fn()
        response_time_ms = round((time.perf_counter() - started_at) * 1000, 2)
        return {"status": "healthy", "response_time_ms": response_time_ms, **extra_info}
    except Exception as exc:
        return {"status": "error", "error": str(exc), "error_type": type(exc).__name__}


def _is_error_status(check_result: HealthCheck) -> bool:
    """True jika hasil satu health check berstatus error."""
    return check_result.get("status") == "error"


@router.get("/liveness")
async def liveness_check():
    """Tanda bahwa proses FastAPI masih hidup."""
    return {
        "status": "alive",
        "timestamp": datetime.now(timezone.utc),
        "uptime_seconds": _uptime_seconds(),
    }


def _uptime_seconds() -> float:
    """Lama proses berjalan sejak start, dalam detik."""
    return time.time() - _startup_time
