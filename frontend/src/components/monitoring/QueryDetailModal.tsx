'use client';
// Komponen: dialog detail satu permintaan pada monitoring.

import { useEffect, useState } from 'react';
import { Clock, Coins, FileSearch, Layers, User } from 'lucide-react';
import InfoField from '@/components/InfoField';
import { errorMessage } from '@/lib/errors';
import { getRequestDetail } from '@/lib/monitoringApi';
import { PIPELINE_STAGE_KEYS, STAGE_LABELS } from '@/lib/monitoringTypes';
import type { RequestDetail } from '@/lib/monitoringTypes';
import {
  deriveDisplayStatus, describeDetailError, fmtDateTime, fmtMs, fmtThousand, fmtUsd, formatChannel, formatDomain,
  formatErrorSource, STATUS_BADGE_CLASS, STATUS_LABEL,
} from '@/lib/monitoringUtils';
import Dialog from './Dialog';
import HBarList from './HBarList';

export default function QueryDetailModal({ requestId, onClose }: { requestId: string; onClose: () => void }) {
  const [data, setData] = useState<RequestDetail | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    getRequestDetail(requestId)
      .then((response) => { if (active) setData(response.data); })
      .catch((reason) => { if (active) setError(describeDetailError(errorMessage(reason))); });
    return () => { active = false; };
  }, [requestId]);

  const displayStatus = data && deriveDisplayStatus(data);

  return (
    <Dialog title="Rincian pertanyaan" onClose={onClose} wide>
      <p className="atable-mono">{requestId}</p>
      <div className="modal-body-scroll">
        {!data && !error && <div className="modal-loading">Memuat rincian…</div>}
        {error && <div className="modal-error">{error}</div>}

        {data && displayStatus && (
          <>
            {/* Pertanyaan + identitas */}
            <div className="detail-question-block">
              <p className="detail-question-text">
                &ldquo;{data.question || '(tidak ada teks pertanyaan)'}&rdquo;
              </p>
              <span className={`status-badge ${STATUS_BADGE_CLASS[displayStatus]}`}>
                {STATUS_LABEL[displayStatus]}
              </span>
            </div>

            <div className="detail-info-grid">
              <InfoField label={<><User size={13} /> Pengguna</>}>{data.username || '—'}</InfoField>
              <InfoField label="Sesi" mono>{data.session_id || '—'}</InfoField>
              <InfoField label="Kanal">{formatChannel(data.channel)}</InfoField>
              <InfoField label="Panduan">{formatDomain(data.domain_detected)}</InfoField>
              <InfoField label={<><Clock size={13} /> Waktu (WITA)</>}>{fmtDateTime(data.created_at)}</InfoField>
              <InfoField label="Lama proses">{fmtMs(data.total_ms)}</InfoField>
            </div>

            {/* Keterangan galat, kalau ada */}
            {data.status === 'error' && (
              <div className="detail-error-box">
                <div className="deb-title">
                  {formatErrorSource(data.error_source)}
                </div>
                {data.error_type && (
                  <div className="deb-detail">{data.error_type}</div>
                )}
                {data.openai_retry_count > 0 && (
                  <div className="deb-retry">
                    Dicoba ulang ke OpenAI {data.openai_retry_count} kali sebelum gagal
                  </div>
                )}
              </div>
            )}

            {/* Lama tiap tahap proses */}
            <div className="detail-section">
              <h4>
                <Layers size={14} /> Lama tiap tahap proses
              </h4>
              <HBarList
                items={PIPELINE_STAGE_KEYS.map((key) => ({
                  label: STAGE_LABELS[key],
                  value: data[key] ?? 0,
                  valueLabel:
                    data[key] != null ? fmtMs(data[key]) : 'tidak dilalui',
                }))}
                numbered
              />
            </div>

            {/* Token dan biaya */}
            {data.status === 'success' && (
              <div className="detail-section">
                <h4>
                  <Coins size={14} /> Token &amp; Biaya
                </h4>
                <div className="detail-info-grid">
                  <InfoField label="Token Input">{fmtThousand(data.input_tokens)}</InfoField>
                  <InfoField label="Token Output">{fmtThousand(data.output_tokens)}</InfoField>
                  <InfoField label="Biaya LLM">{fmtUsd(data.llm_cost_usd)}</InfoField>
                  <InfoField label="Biaya Embedding">{fmtUsd(data.embedding_cost_usd, 6)}</InfoField>
                </div>
              </div>
            )}

            {/* Bagian panduan kandidat beserta skornya */}
            {data.retrieval_detail && data.retrieval_detail.length > 0 && (
              <div className="detail-section">
                <h4>
                  <FileSearch size={14} /> Bagian panduan kandidat ({data.retrieval_detail.length})
                </h4>
                <div className="atable-scroll">
                  <table className="atable atable-compact">
                    <thead>
                      <tr>
                        <th>Dokumen</th>
                        <th>Skor</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[...data.retrieval_detail]
                        .sort((a, b) => b.score - a.score)
                        .map((c) => (
                          <tr key={c.parent_id}>
                            <td className="atable-question" title={c.parent_id}>
                              {c.title || c.parent_id}
                            </td>
                            <td className="atable-mono">
                              {c.score.toFixed(4)}
                            </td>
                            <td>
                              <span
                                className={`status-badge ${c.accepted ? 'status-success' : 'status-neutral'}`}
                              >
                                {c.accepted ? 'Diterima' : 'Ditolak'}
                              </span>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
            {data.is_no_relevant_doc && (
              <div className="detail-section">
                <div className="empty-state">
                  <p>Tidak ada dokumen relevan yang ditemukan untuk pertanyaan ini.</p>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </Dialog>
  );
}
