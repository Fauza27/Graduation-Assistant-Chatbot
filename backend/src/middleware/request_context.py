"""Sediakan ID request dan trace yang stabil, tanpa mencatat isi request."""

from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware

from src.monitoring.tracing import current_trace_id


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Beri setiap request ID server sendiri dan teruskan ke header balasan."""

    async def dispatch(self, request, call_next):
        """Buat ID request unik, pasang ke state, dan sematkan di header balasan."""
        # A caller-supplied ID may be reused across users or requests. Database
        # metrics and trace keys must identify a single server-side execution.
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        trace_id = current_trace_id()
        if trace_id:
            response.headers["X-Trace-ID"] = trace_id
        return response
