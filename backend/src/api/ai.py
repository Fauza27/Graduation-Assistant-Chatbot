import re
import unicodedata
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from loguru import logger
from pydantic import BaseModel, Field, field_validator

from config.settings import get_settings
from src.auth.jwt_utils import verify_access_token
from src.monitoring.context import (
    RequestMetricsCollector,
    clear_current,
    end_stage,
    new_collector,
    start_stage,
)
from src.monitoring.errors import (
    OpenAIServiceError,
    RetrievalError,
    SessionAccessError,
    SupabaseServiceError,
    classify_exception,
)
from src.monitoring.writer import persist_metrics, persist_quota_rejection
from src.services.ai_services import chat as chat_service
from src.services.quota_service import check_and_update_quota
from src.services.request_guard import RequestDeadlineExceeded, run_with_deadline
from src.monitoring.tracing import current_trace_id, trace_span

router = APIRouter(prefix="/ai", tags=["AI Chatbot"])
settings = get_settings()

# Konstanta validasi & sanitasi
_SESSION_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+\Z")
_DISALLOWED_UNICODE_CATEGORIES = frozenset({"Cc", "Cf"})


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=500, description="Pertanyaan dari user")
    session_id: str = Field(..., description="ID sesi percakapan unik per user")
    channel: Literal["website", "telegram"] = Field(
        default="website", description="Channel pengirim request (website/telegram)"
    )

    @field_validator("query")
    @classmethod
    def sanitize_query(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Pertanyaan tidak boleh kosong")

        sanitized = sanitize_input(v.strip(), max_length=500)
        if not sanitized:
            raise ValueError("Pertanyaan mengandung karakter yang tidak valid")

        if len(sanitized) < 3:
            raise ValueError("Pertanyaan terlalu pendek (minimal 3 karakter)")

        return sanitized

    @field_validator("session_id")
    @classmethod
    def validate_session_id_field(cls, v: str) -> str:
        if not validate_session_id(v):
            raise ValueError("Format Session ID tidak valid")
        return v


class ChatResponse(BaseModel):
    request_id: str | None = None
    answer: str
    num_docs: int
    session_id: str
    sources: list[dict] = Field(default_factory=list)

    # Legacy fields dari sistem intent-first terdahulu (dipertahankan untuk backward compatibility)
    intent: str | None = Field(default=None, description="Legacy field: bernilai None pada arsitektur Retrieval-First")
    confidence: float | None = Field(default=None, description="Legacy field: bernilai None pada arsitektur Retrieval-First")
    reasoning: str | None = Field(default=None, description="Legacy field: bernilai None pada arsitektur Retrieval-First")

    error: str | None = None


def sanitize_input(text: str, max_length: int = 1000) -> str:
    """Sanitize user input untuk pertanyaan natural Indonesia.

    Mempertahankan tab, newline, carriage return, dan teks natural,
    serta menyaring karakter kontrol (Cc) dan format/bidi override (Cf).
    """
    if not isinstance(text, str):
        return ""

    cleaned_chars = [
        ch for ch in text
        if (32 <= ord(ch) <= 126 or ch in "\t\n\r")
        or unicodedata.category(ch) not in _DISALLOWED_UNICODE_CATEGORIES
    ]
    text = "".join(cleaned_chars)

    # Normalisasi spasi per baris dan bersihkan whitespace awal/akhir
    lines = [" ".join(line.split()) for line in text.splitlines()]
    text = "\n".join(lines).strip()

    # Truncate dilakukan setelah pembersihan & normalisasi
    return text[:max_length]


def validate_session_id(session_id: str) -> bool:
    """Validate session ID format (alphanumeric, underscore, hyphen, 3-100 karakter)."""
    if not session_id or not (3 <= len(session_id) <= 100):
        return False
    return bool(_SESSION_ID_PATTERN.match(session_id))


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Chat with AI Chatbot",
    description="Kirim pertanyaan ke chatbot RAG PI, KKP, dan TA",
)
async def chat_endpoint(body: ChatRequest, request: Request):
    """Endpoint POST /api/ai/chat ("pelayan di meja depan").

    Langkah:
        1. Buat collector monitoring untuk request ini.
        2. Cek channel + login (JWT) -> dapat mahasiswa_id dan username.
        3. Jalankan process_chat() di thread terpisah dengan batas waktu:
           cek kuota harian, lalu panggil chat() di ai_services.py.
        4. Bungkus hasil menjadi ChatResponse.
        5. Error diubah menjadi kode HTTP: 403, 503, 504, atau 500.
    """
    # Langkah 1: buku catatan monitoring untuk request ini
    collector = _start_request_collector(body, request)
    start_stage("validation")
    try:
        # Langkah 2: siapa yang bertanya?
        mahasiswa_id, username = _identify_user(body, request)
        collector.mahasiswa_id = mahasiswa_id
        collector.username = username
        end_stage()  # menutup "validation" — kuota & chat_service TIDAK dihitung sebagai validation

        # Langkah 3: cek kuota + jalankan chat di thread terpisah dengan batas waktu
        result = await _run_chat_with_deadline(body, mahasiswa_id, username)

        # Langkah 4: bungkus hasil menjadi response JSON
        return _build_chat_response(collector, body, result)
    # Langkah 5: ubah setiap jenis error menjadi kode HTTP yang sesuai
    except SessionAccessError as exc:
        # Handler global menerjemahkan error kepemilikan sesi menjadi HTTP 403.
        _record_endpoint_error(collector, exc, default_status_code=403)
        raise
    except RequestDeadlineExceeded as exc:
        _record_endpoint_error(collector, exc, default_status_code=504)
        raise HTTPException(
            status_code=504,
            detail="Pemrosesan melewati batas waktu. Silakan coba lagi.",
        ) from exc
    except (RetrievalError, OpenAIServiceError, SupabaseServiceError) as exc:
        _record_endpoint_error(collector, exc, default_status_code=503)
        raise HTTPException(
            status_code=503,
            detail="Layanan pendukung AI sedang tidak tersedia. Silakan coba lagi.",
            headers={"Retry-After": "5"},
        ) from exc
    except HTTPException as exc:
        _record_endpoint_error(collector, exc)
        raise
    except Exception as e:
        logger.error(f"Endpoint /chat error: {e}")
        _record_endpoint_error(collector, e, default_status_code=500)
        raise HTTPException(
            status_code=500,
            detail="Terjadi kesalahan internal. Silakan coba lagi nanti."
        )
    finally:
        clear_current()


def _start_request_collector(body: ChatRequest, request: Request) -> RequestMetricsCollector:
    """Buat collector monitoring dan pasang request_id serta trace_id request ini."""
    collector = new_collector(session_id=body.session_id, channel=body.channel, question=body.query)
    request_id = getattr(request.state, "request_id", None)
    if isinstance(request_id, str) and request_id:
        collector.request_id = request_id
    collector.trace_id = current_trace_id()
    return collector


def _identify_user(body: ChatRequest, request: Request) -> tuple[str, str]:
    """Tentukan pengirim berdasarkan channel.

    - website  -> wajib token JWT mahasiswa (lihat _authenticate_website_user).
    - telegram -> ditolak di sini; pesan Telegram harus lewat webhook.
    - lainnya  -> ditolak (400).
    """
    if body.channel == "telegram":
        raise HTTPException(
            status_code=403,
            detail="Akses chat Telegram murni diproses melalui Webhook internal."
        )
    if body.channel == "website":
        return _authenticate_website_user(request)
    raise HTTPException(status_code=400, detail="Channel tidak dikenali")


def _authenticate_website_user(request: Request) -> tuple[str, str]:
    """Verifikasi Bearer token dari header Authorization untuk channel website.

    Mengembalikan (mahasiswa_id, username) jika valid; melempar HTTPException
    (401/403) jika token tidak ada, tidak valid, atau role tidak sesuai.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token Authorization (Bearer) diperlukan")

    token = auth_header[len("Bearer "):].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty token")
        
    payload = verify_access_token(token)

    # Consistent role validation
    actual_role = payload.get("role")
    if actual_role != "mahasiswa":
        logger.warning("[chat] Ditolak: role token bukan mahasiswa ({})", actual_role)
        raise HTTPException(
            status_code=403,
            detail="Role mahasiswa diperlukan untuk mengakses AI Chatbot",
        )

    mahasiswa_id = payload.get("sub")
    if not mahasiswa_id:
        raise HTTPException(status_code=401, detail="Token tidak valid: sub (mahasiswa_id) tidak ditemukan")

    username = payload.get("username", "Mahasiswa")
    return str(mahasiswa_id), username


async def _run_chat_with_deadline(body: ChatRequest, mahasiswa_id: str, username: str) -> dict:
    """Jalankan cek kuota + chat_service di thread terpisah dengan batas waktu.

    Kuota dicek DI DALAM pekerjaan ini, supaya request yang ditolak karena
    server penuh tidak ikut mengurangi kuota harian.
    """
    def process_chat():
        if mahasiswa_id:
            _enforce_daily_quota(body, mahasiswa_id)
        return chat_service(
            query=body.query,
            session_id=body.session_id,
            username=username,
            channel=body.channel,
            mahasiswa_id=mahasiswa_id,
        )

    with trace_span(
        "chat.process",
        session_id=body.session_id,
        channel=body.channel,
    ):
        return await run_with_deadline(process_chat)


def _enforce_daily_quota(body: ChatRequest, mahasiswa_id: str) -> None:
    """Tolak request (429) jika mahasiswa sudah melampaui kuota harian."""
    quota_allowed = check_and_update_quota(
        user_id=mahasiswa_id,
        daily_limit=settings.RATE_LIMIT_REQUESTS,
        allow_on_failure=False,
    )

    if not quota_allowed:
        persist_quota_rejection(
            session_id=body.session_id,
            channel=body.channel,
            mahasiswa_id=mahasiswa_id,
        )
        raise HTTPException(
            status_code=429,
            detail=f"Anda telah mencapai batas kuota harian. Maksimal {settings.RATE_LIMIT_REQUESTS} pertanyaan per hari."
        )


def _build_chat_response(
    collector: RequestMetricsCollector,
    body: ChatRequest,
    result: dict,
) -> ChatResponse:
    """Bungkus hasil chat_service menjadi ChatResponse."""
    return ChatResponse(
        request_id=collector.request_id,
        answer=result["answer"],
        num_docs=result["num_docs"],
        session_id=body.session_id,
        sources=result.get("sources", []),
        intent=result.get("intent"),
        confidence=result.get("confidence"),
        reasoning=result.get("reasoning"),
        error=result.get("error"),
    )


def _record_endpoint_error(
    collector: RequestMetricsCollector,
    exc: Exception,
    default_status_code: int = 500,
) -> None:
    """Catat status error ke collector dan simpan metrik jika belum tercatat."""
    if getattr(collector, "_persisted", False):
        return

    if isinstance(exc, HTTPException):
        http_status = exc.status_code
        if http_status == 429:
            collector.status = "quota_rejected"
            collector.error_source = "rate_limit"
        elif http_status == 403:
            collector.status = "error"
            collector.error_source = "channel_restriction"
        elif http_status == 401:
            collector.status = "error"
            collector.error_source = "authentication"
        else:
            collector.status = "error"
            collector.error_source = "validation"
        collector.error_type = "HTTPException"
    else:
        http_status = default_status_code
        error_source, error_type = classify_exception(exc)
        collector.status = "error"
        collector.error_source = error_source
        collector.error_type = error_type

    collector.http_status = http_status
    persist_metrics(collector)
