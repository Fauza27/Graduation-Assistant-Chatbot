'use client';
// Komponen: panel detail dan formulir chunk terpilih.

import { useRouter } from 'next/navigation';
import { Loader2, Maximize2, PanelsTopLeft, X } from 'lucide-react';
import { useAdminStore } from '@/lib/adminStore';
import { useChunkDetail } from '@/lib/useChunkDetail';
import ChunkEditForm from './ChunkEditForm';
import EmptyState from './EmptyState';

/** Panel kanan dasbor untuk menyunting chunk yang dipilih. */
export default function ChunkDetailPanel() {
  const router = useRouter();
  const { selectedChildId, selectChild } = useAdminStore();

  return (
    <aside className={`detail-panel ${selectedChildId ? 'show' : ''}`}>
      {selectedChildId && (
        <div className="detail-panel-head">
          <h3>Detail Chunk</h3>
          <div className="detail-panel-headbtns">
            <button
              className="icon-btn icon-btn-sm"
              title="Buka Editor Penuh"
              onClick={() => router.push(`/admin/dashboard/chunks/${selectedChildId}`)}
              type="button"
            >
              <Maximize2 className="icon-xs" />
            </button>
            <button
              className="icon-btn icon-btn-sm"
              title="Tutup Panel"
              onClick={() => selectChild(null, null)}
              type="button"
            >
              <X className="icon-xs" />
            </button>
          </div>
        </div>
      )}
      <div className="detail-panel-body"><SelectedChunkForm /></div>
    </aside>
  );
}

/** Formulir chunk yang dipilih, dipakai panel dasbor dan tampilan HP. */
export function SelectedChunkForm() {
  const { selectedChildId, selectChild } = useAdminStore();
  const { detail, isLoading, updateDetail } = useChunkDetail(selectedChildId);

  if (!selectedChildId) {
    return (
      <EmptyState icon={PanelsTopLeft} title="Pilih child chunk">
        Pilih chunk dari kolom sebelumnya untuk melihat detail.
      </EmptyState>
    );
  }
  if (isLoading) {
    return (
      <div className="empty-state">
        <Loader2 className="spin" size={32} color="var(--purple-primary)" />
        <p>Memuat detail chunk...</p>
      </div>
    );
  }
  if (!detail) {
    return <div className="empty-state"><p>Chunk tidak ditemukan atau gagal dimuat.</p></div>;
  }
  return (
    <ChunkEditForm
      key={detail.id}
      chunk={detail}
      onChange={updateDetail}
      onDeleted={() => selectChild(null, null)}
    />
  );
}
