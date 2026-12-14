'use client';
// Komponen: dialog status proses embedding ulang.

import { useEffect, useEffectEvent, useState } from 'react';
import { AlertCircle, CheckCircle2, X } from 'lucide-react';
import { getEditStatus, triggerReembed } from '@/lib/adminApi';
import type { EditLogStatus } from '@/lib/adminTypes';
import { errorMessage } from '@/lib/errors';

const POLL_INTERVAL_MS = 1500;

/** `step` = jumlah langkah yang sudah selesai; langkah berikutnya sedang berjalan. */
const STATUS_VIEW: Record<EditLogStatus | 'starting', { label: string; badge: string; progress: number; step: number }> = {
  starting: { label: 'Memulai', badge: 'status-info', progress: 14, step: 0 },
  pending: { label: 'Dalam antrean', badge: 'status-info', progress: 40, step: 0 },
  processing: { label: 'Memproses', badge: 'status-info', progress: 72, step: 1 },
  success: { label: 'Selesai', badge: 'status-success', progress: 100, step: 3 },
  failed: { label: 'Gagal', badge: 'status-danger', progress: 100, step: 0 },
};

const STEPS = [
  { title: 'Dalam Antrean', desc: 'Perubahan tersimpan, menunggu giliran diproses.' },
  { title: 'Menghasilkan Embedding', desc: 'Menghubungi AI provider dan memperbarui penyimpanan vektor.' },
  { title: 'Selesai', desc: 'Vector chunk telah diperbarui dan siap dipakai.' },
];

export default function ReembedStatusModal({ childId, onDone, onClose }: {
  childId: string;
  onDone: (finalStatus: 'success' | 'failed') => void;
  onClose: () => void;
}) {
  const [status, setStatus] = useState<EditLogStatus | 'starting'>('starting');
  const [failure, setFailure] = useState('');
  const view = STATUS_VIEW[status];
  const isFailed = status === 'failed';
  const isFinished = isFailed || status === 'success';
  const isPolling = status === 'pending' || status === 'processing';

  const checkStatus = useEffectEvent(async () => {
    try {
      const result = await getEditStatus(childId);
      setStatus(result.status);
      if (result.status === 'failed') setFailure(result.error_message || 'Gagal saat memproses re-embed.');
      if (result.status === 'success' || result.status === 'failed') onDone(result.status);
    } catch {
      // Gangguan jaringan sesaat: dicoba lagi pada pemeriksaan berikutnya.
    }
  });

  useEffect(() => {
    if (status !== 'starting') return;
    triggerReembed(childId)
      .then((result) => setStatus(result.status))
      .catch((error) => {
        setFailure(errorMessage(error, 'Gagal memulai proses re-embed.'));
        setStatus('failed');
      });
  }, [status, childId]);

  useEffect(() => {
    if (!isPolling) return;
    const timer = setInterval(checkStatus, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [isPolling]);

  return (
    <div className="modal-overlay show">
      <div className="modal-card">
        <div className="modal-head">
          <div className="flex min-w-0 flex-col items-start gap-1">
            <h3>Sinkronisasi Vector DB</h3>
            <span className={`status-badge ${view.badge}`}>{view.label}</span>
          </div>
          <button
            className="icon-btn icon-btn-sm"
            onClick={onClose}
            disabled={!isFinished}
            type="button"
            aria-label={isFinished ? 'Tutup' : 'Proses sedang berjalan'}
            title={isFinished ? 'Tutup' : 'Tunggu sampai proses selesai'}
          >
            <X className="icon-xs" />
          </button>
        </div>
        <p className="modal-sub">
          Chunk <strong>{childId.slice(0, 12)}...</strong> sedang disinkronkan ke Vector DB. Tutup modal setelah
          status selesai.
        </p>

        <div className={`reembed-progress ${isFailed ? 'failed' : ''}`}>
          <div style={{ width: `${view.progress}%` }} />
        </div>

        {isFailed ? (
          <div className="empty-state reembed-failure">
            <div className="modal-danger-icon"><AlertCircle size={24} /></div>
            <h3>Re-embed Gagal</h3>
            <p>{failure}</p>
          </div>
        ) : (
          <div className="reembed-steps">
            {STEPS.map(({ title, desc }, index) => (
              <div
                key={title}
                className={`reembed-step ${index < view.step ? 'done' : ''} ${index === view.step ? 'active' : ''}`}
              >
                <div className="step-dot">{index + 1}</div>
                <div className="step-info">
                  <div className="step-title">{title}</div>
                  <div className="step-desc">{desc}</div>
                </div>
              </div>
            ))}
          </div>
        )}

        {status === 'success' && (
          <div className="reembed-success-banner">
            <CheckCircle2 size={16} />
            <p>Chunk berhasil disinkronisasi ke Vector DB dan langsung siap dipakai.</p>
          </div>
        )}

        <div className="modal-actions">
          {isFailed ? (
            <>
              <button className="btn btn-outline-gray" onClick={onClose} type="button">Tutup</button>
              <button className="btn btn-primary" onClick={() => setStatus('starting')} type="button">Coba Lagi</button>
            </>
          ) : (
            <button
              className={`btn ${isFinished ? 'btn-primary' : 'btn-outline-gray'}`}
              onClick={onClose}
              disabled={!isFinished}
              type="button"
            >
              {isFinished ? 'Selesai' : 'Sedang diproses'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
