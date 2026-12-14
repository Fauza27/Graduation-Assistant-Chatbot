// Komponen: lencana status embedding sebuah chunk.
import type { EmbeddingStatus } from '@/lib/adminTypes';

const BADGES: Record<EmbeddingStatus, { label: string; className: string }> = {
  success: { label: 'Tersinkronisasi', className: 'status-success' },
  stale: { label: 'Perlu Re-embed', className: 'status-warning' },
  failed: { label: 'Gagal', className: 'status-danger' },
  pending: { label: 'Pending', className: 'status-info' },
};

export default function EmbeddingStatusBadge({ status }: { status: EmbeddingStatus }) {
  const { label, className } = BADGES[status];
  return <span className={`status-badge ${className}`}>{label}</span>;
}
