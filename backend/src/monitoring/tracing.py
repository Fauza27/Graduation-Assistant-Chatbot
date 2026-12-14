"""Pelacakan OpenTelemetry.

Selama OTEL_ENABLED=false modul ini tidak melakukan apa-apa, dan paket opentelemetry
tidak diimpor sehingga tidak wajib terpasang di komputer pengembang.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from loguru import logger

from config.settings import get_settings


def configure_telemetry(app: Any) -> None:
    """Pasang pelacakan pada aplikasi FastAPI bila diaktifkan di pengaturan."""
    if not get_settings().OTEL_ENABLED:
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    _install_tracer_provider()
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,health/liveness,health/readiness")


@lru_cache(maxsize=1)
def _install_tracer_provider() -> None:
    """Pasang penyedia span sekali saja untuk seluruh proses."""
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    settings = get_settings()
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": settings.OTEL_SERVICE_NAME,
                "service.version": settings.VERSION,
                "deployment.environment.name": settings.ENVIRONMENT,
            }
        )
    )
    if settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        exporter = OTLPSpanExporter(
            endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT,
            headers=_parse_headers(settings.OTEL_EXPORTER_OTLP_HEADERS),
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    logger.info("OpenTelemetry aktif untuk service {}", settings.OTEL_SERVICE_NAME)


def _parse_headers(value: str | None) -> dict[str, str] | None:
    """Ubah "kunci=nilai,kunci=nilai" menjadi dict header."""
    pairs = (item.partition("=") for item in (value or "").split(","))
    return {key.strip(): text.strip() for key, _, text in pairs if key.strip()} or None


@contextmanager
def trace_span(name: str, **attributes: Any) -> Iterator[None]:
    """Catat satu tahap sebagai span."""
    if not get_settings().OTEL_ENABLED:
        yield
        return
    from opentelemetry import trace

    known_attributes = {key: value for key, value in attributes.items() if value is not None}
    tracer = trace.get_tracer("graduation-assistant")
    with tracer.start_as_current_span(name, attributes=known_attributes):
        yield


def current_trace_id() -> str | None:
    """ID trace yang sedang aktif, atau None bila pelacakan dimatikan."""
    if not get_settings().OTEL_ENABLED:
        return None
    from opentelemetry import trace

    context = trace.get_current_span().get_span_context()
    return trace.format_trace_id(context.trace_id) if context.is_valid else None


def add_current_span_attribute(name: str, value: str) -> None:
    """Tambahkan atribut pada span yang sedang aktif, bila pelacakan menyala."""
    if not get_settings().OTEL_ENABLED:
        return
    from opentelemetry import trace

    trace.get_current_span().set_attribute(name, value)
