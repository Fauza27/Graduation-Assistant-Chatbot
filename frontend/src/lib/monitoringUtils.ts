// Label dan format tampilan halaman Monitoring.
import type { ProblemKind, RequestDetail } from './monitoringTypes';

export const KIND_LABELS: Record<ProblemKind, string> = {
  quota: 'Kuota harian habis',
  model: 'Galat model bahasa',
  retrieval: 'Galat pencarian dokumen',
  timeout: 'Melewati batas waktu',
  other: 'Galat lain',
  unanswered: 'Tidak terjawab',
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
  error: 'Galat',
  quota_rejected: 'Kuota habis',
};

const ERROR_SOURCE_LABELS: Record<string, string> = {
  openai: 'Galat layanan model bahasa (OpenAI)',
  supabase: 'Galat basis data (Supabase)',
  retrieval: 'Galat pencarian dokumen',
  timeout: 'Melewati batas waktu',
  validation: 'Masukan tidak valid',
  authentication: 'Galat autentikasi',
  rate_limit: 'Batas permintaan tercapai',
};

export const formatErrorSource = (source: string | null) =>
  ERROR_SOURCE_LABELS[source || ''] || source || 'Galat tidak diketahui';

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

const REQUEST_ID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** ID permintaan yang diketik admin; null bila bentuknya bukan ID permintaan. */
export function parseRequestId(input: string): string | null {
  const requestId = input.trim().toLowerCase();
  return REQUEST_ID_PATTERN.test(requestId) ? requestId : null;
}

/** Pesan galat jendela rincian dalam bahasa yang dipahami admin. */
export function describeDetailError(message: string): string {
  return message === 'request_id tidak ditemukan'
    ? 'Permintaan dengan ID tersebut tidak ditemukan.'
    : message;
}
