"""Jalankan pekerjaan AI di thread terpisah dengan batas waktu.

Membuat jawaban chatbot itu berat (embedding, database, LLM) dan blocking.
Supaya server tetap bisa menerima request lain, pekerjaan itu dijalankan di
thread lain dengan ``asyncio.to_thread``. Fungsi tersebut otomatis membawa
konteks request (termasuk collector monitoring) ke thread itu.

Jika jawaban belum selesai dalam ``REQUEST_TIMEOUT`` detik, mahasiswa langsung
mendapat error 504. Thread Python tidak bisa dihentikan paksa, jadi pekerjaan
tetap berjalan di belakang; penanda "abandoned" mencegah jawaban yang terlambat
ikut tersimpan ke riwayat.

Jumlah request bersamaan dibatasi oleh Cloud Run (containerConcurrency), dan
jumlah thread oleh executor bawaan yang diatur di lifespan aplikasi.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TypeVar

from config.settings import get_settings
from src.monitoring.context import get_current
from src.monitoring.errors import RequestDeadlineExceeded

T = TypeVar("T")


async def run_with_deadline(operation: Callable[[], T], timeout: float | None = None) -> T:
    """Jalankan ``operation`` di thread lain; lempar RequestDeadlineExceeded jika terlalu lama."""
    deadline = timeout if timeout is not None else get_settings().REQUEST_TIMEOUT
    try:
        return await asyncio.wait_for(asyncio.to_thread(operation), timeout=deadline)
    except asyncio.TimeoutError as exc:
        _mark_response_abandoned()
        raise RequestDeadlineExceeded(f"Pemrosesan melewati batas {deadline:g} detik") from exc
    except asyncio.CancelledError:
        # Klien memutus koneksi: jawaban yang nanti selesai juga tidak disimpan.
        _mark_response_abandoned()
        raise


def _mark_response_abandoned() -> None:
    """Beri tahu chat() bahwa tidak ada lagi yang menunggu jawabannya."""
    collector = get_current()
    if collector is not None:
        collector._response_abandoned.set()
