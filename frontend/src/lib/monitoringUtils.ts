// Label dan format tampilan halaman Monitoring.
import type { ProblemKind, RequestDetail } from './monitoringTypes';

export const KIND_LABELS: Record<ProblemKind, string> = {
  quota: 'Kuota harian habis',
  model: 'Layanan AI tidak merespons',
  retrieval: 'Pencarian panduan gagal',
  database: 'Basis data gagal',
  timeout: 'Waktu proses habis',
  other: 'Gagal karena sebab lain',
  unanswered: 'Tidak terjawab',
};

/** Penjelasan satu kalimat di bawah setiap kartu, untuk pembaca yang bukan pengembang. */
export const KIND_HINTS: Record<ProblemKind, string> = {
  quota: 'Mahasiswa sudah memakai jatah pertanyaan hariannya, jadi pertanyaan ditolak.',
  model: 'Layanan AI (OpenAI) gagal atau tidak membalas saat menyusun jawaban.',
  retrieval: 'Sistem gagal mencari bagian panduan yang dipakai untuk menjawab.',
  database: 'Sistem gagal membaca atau menyimpan data percakapan atau kuota.',
  timeout: 'Jawaban tidak selesai dalam batas waktu yang ditetapkan.',
  other: 'Kegagalan di luar jenis di atas. Buka rinciannya di tabel.',
  unanswered: 'Diproses tanpa kendala, tetapi tidak ada bagian panduan yang cocok, '
    + 'jadi chatbot menjawab bahwa informasinya tidak tersedia.',
};

// Nilai `domain_detected` dari backend. NONE = kolomnya kosong.
const DOMAIN_LABELS: Record<string, string> = {
  PI: 'Panduan PI',
  KKP: 'Panduan KKP',
  SKRIPSI: 'Panduan Skripsi',
  NON_SKRIPSI: 'Panduan Non-Skripsi',
  MULTI_DOMAIN: 'Lebih dari satu panduan',
  UNKNOWN: 'Tidak menyebut panduan tertentu',
  NONE: 'Berhenti sebelum pencarian',
};

export const formatDomain = (domain: string | null | undefined) =>
  DOMAIN_LABELS[domain || 'NONE'] || domain || '';

export function formatChannel(channel: string | null | undefined): string {
  if (channel === 'website') return 'Website';
  if (channel === 'telegram') return 'Telegram';
  return channel || 'Lainnya';
}

// ---- Status dan galat pada jendela rincian ----

export type DisplayStatus = 'success' | 'timeout' | 'error' | 'quota_rejected';

export function deriveDisplayStatus(row: Pick<RequestDetail, 'status' | 'error_type'>): DisplayStatus {
  if (row.status === 'quota_rejected') return 'quota_rejected';
  if (row.status === 'success') return 'success';
  return (row.error_type || '').toLowerCase().includes('timeout') ? 'timeout' : 'error';
}

export const STATUS_BADGE_CLASS: Record<DisplayStatus, string> = {
  success: 'status-success',
  timeout: 'status-danger',
  error: 'status-danger',
  quota_rejected: 'status-warning',
};

export const STATUS_LABEL: Record<DisplayStatus, string> = {
  success: 'Berhasil',
  timeout: 'Melewati batas waktu',
  error: 'Gagal',
  quota_rejected: 'Kuota habis',
};

const ERROR_SOURCE_LABELS: Record<string, string> = {
  openai: 'Layanan AI (OpenAI) tidak merespons',
  supabase: 'Basis data (Supabase) gagal',
  retrieval: 'Pencarian panduan gagal',
  timeout: 'Waktu proses habis',
  validation: 'Masukan tidak valid',
  authentication: 'Login tidak valid',
  rate_limit: 'Batas permintaan tercapai',
};

export const formatErrorSource = (source: string | null) =>
  ERROR_SOURCE_LABELS[source || ''] || source || 'Penyebab tidak diketahui';

// ---- Angka dan waktu ----

export function fmtThousand(n: number | null | undefined): string {
  return n == null ? '—' : Math.round(n).toLocaleString('id-ID');
}

export function fmtMs(n: number | null | undefined): string {
  return n == null ? '—' : `${Math.round(n)} ms`;
}

export function fmtSeconds(ms: number | null | undefined): string {
  return ms == null ? '—' : `${(ms / 1000).toLocaleString('id-ID', { maximumFractionDigits: 1 })} detik`;
}

export function fmtUsd(n: number | null | undefined, digits = 4): string {
  return n == null ? '—' : `$${n.toFixed(digits)}`;
}

const witaDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Makassar' });
const witaDateTime = new Intl.DateTimeFormat('id-ID', {
  timeZone: 'Asia/Makassar', dateStyle: 'medium', timeStyle: 'short',
});

export const fmtDateTime = (iso: string) => witaDateTime.format(new Date(iso));

/** Tanggal paling awal di Monitoring; sama dengan MONITORING_START di backend/src/api/admin_metrics.py. */
export const MONITORING_START = '2026-11-09';

/** Tanggal WITA (YYYY-MM-DD) untuk `daysAgo` hari yang lalu; 0 = hari ini. */
export const witaDay = (daysAgo = 0) => witaDate.format(new Date(Date.now() - daysAgo * 86_400_000));

/** Pesan galat jendela rincian dalam bahasa yang dipahami admin. */
export function describeDetailError(message: string): string {
  return message === 'request_id tidak ditemukan'
    ? 'Permintaan dengan ID tersebut tidak ditemukan.'
    : message;
}
