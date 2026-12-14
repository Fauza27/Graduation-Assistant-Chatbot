'use client';
// Komponen: formulir penyuntingan satu chunk.

import { useState } from 'react';
import { RefreshCw, Trash2 } from 'lucide-react';
import InfoField from '@/components/InfoField';
import { deleteChunk, saveChunk } from '@/lib/adminApi';
import { useAdminStore } from '@/lib/adminStore';
import type { ChunkDetail, EmbeddingStatus } from '@/lib/adminTypes';
import { changedFields } from '@/lib/chunkDraft';
import type { ChunkFields } from '@/lib/chunkDraft';
import { errorMessage } from '@/lib/errors';
import { showToast } from '@/lib/toast';
import DeleteConfirmModal from './DeleteConfirmModal';
import EmbeddingStatusBadge from './EmbeddingStatusBadge';
import ReembedStatusModal from './ReembedStatusModal';

const TABS = [{ id: 'metadata', label: 'Metadata' }, { id: 'content', label: 'Content' }] as const;

/**
 * Formulir sunting satu chunk. Isian awal diambil dari `chunk` sekali saja, jadi
 * pemanggil memberi `key={chunk.id}` agar isian dimulai ulang saat chunk berganti.
 */
export default function ChunkEditForm({ chunk, onChange, onDeleted, layout = 'sidebar' }: {
  chunk: ChunkDetail;
  /** Dipanggil dengan kolom yang baru berubah di server. */
  onChange: (changes: Partial<ChunkDetail>) => void;
  onDeleted: () => void;
  layout?: 'sidebar' | 'full';
}) {
  const setChunkStatus = useAdminStore((state) => state.setChunkStatus);
  const removeChunk = useAdminStore((state) => state.removeChunk);
  const [draft, setDraft] = useState<ChunkFields>({ title: chunk.title, pages: chunk.pages, content: chunk.content });
  const [activeTab, setActiveTab] = useState<(typeof TABS)[number]['id']>('metadata');
  const [isSaving, setIsSaving] = useState(false);
  const [openModal, setOpenModal] = useState<'reembed' | 'delete' | null>(null);
  const isSidebar = layout === 'sidebar';

  const edit = (changes: Partial<ChunkFields>) => setDraft((current) => ({ ...current, ...changes }));

  const applyStatus = (embedding_status: EmbeddingStatus, savedFields: Partial<ChunkFields> = {}) => {
    setChunkStatus(chunk.id, embedding_status);
    onChange({ ...savedFields, embedding_status });
  };

  const handleSave = async () => {
    // `chunk` selalu berisi versi terakhir di server karena diperbarui lewat `onChange`.
    const updates = changedFields(draft, chunk);
    if (Object.keys(updates).length === 0) {
      showToast('Tidak ada perubahan.');
      return;
    }
    setIsSaving(true);
    try {
      const { message, embedding_status } = await saveChunk(chunk.id, updates);
      applyStatus(embedding_status, updates);
      showToast(message);
    } catch (error) {
      showToast(errorMessage(error, 'Gagal menyimpan.'));
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    try {
      const { message, parent_deleted } = await deleteChunk(chunk.id);
      removeChunk(chunk.id, parent_deleted);
      showToast(message);
      setOpenModal(null);
      onDeleted();
    } catch (error) {
      showToast(errorMessage(error, 'Gagal menghapus chunk.'));
    }
  };

  return (
    <div className={`chunk-form ${isSidebar ? '' : 'chunk-form-full'}`}>
      <div className={isSidebar ? 'detail-tabs' : 'edit-tabs'}>
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            className={`tab-btn ${activeTab === id ? 'active' : ''}`}
            onClick={() => setActiveTab(id)}
            type="button"
          >
            {label}
          </button>
        ))}
      </div>

      <div className="chunk-form-body">
        {activeTab === 'metadata' ? (
          <div className="form-grid">
            <label className="field span-2">
              <span>Judul Child Chunk</span>
              <input className="input" value={draft.title} onChange={(event) => edit({ title: event.target.value })} />
            </label>
            <label className="field">
              <span>Halaman (Pages)</span>
              <input className="input" value={draft.pages} onChange={(event) => edit({ pages: event.target.value })} />
            </label>
            <div className="field">
              <span>Status Embedding</span>
              <div className="mt-2.5"><EmbeddingStatusBadge status={chunk.embedding_status} /></div>
            </div>
            <div className="field span-2 mt-1.5">
              <span>Info Parent Chunk (Read-only)</span>
              <div className="meta-row-2">
                <InfoField label="Domain">{chunk.domain}</InfoField>
                <InfoField label="Dokumen">{chunk.source}</InfoField>
                <InfoField label="Bab">{chunk.section}</InfoField>
                <InfoField label="Parent Title">{chunk.parent.title}</InfoField>
              </div>
            </div>
          </div>
        ) : (
          <label className="field chunk-content-field">
            <span>Konten Teks</span>
            <textarea
              className="textarea"
              value={draft.content}
              onChange={(event) => edit({ content: event.target.value })}
            />
          </label>
        )}
      </div>

      <div className={isSidebar ? 'detail-panel-actions' : 'edit-actionbar'}>
        <button
          className="btn btn-outline-gray btn-sm"
          onClick={() => setOpenModal('reembed')}
          type="button"
          aria-label="Re-embed chunk"
        >
          <RefreshCw className="icon-sm" />
          {!isSidebar && 'Re-Embed'}
        </button>
        <button
          className="btn btn-danger btn-sm"
          onClick={() => setOpenModal('delete')}
          type="button"
          aria-label="Hapus child chunk"
        >
          <Trash2 className="icon-sm" />
          {!isSidebar && 'Delete'}
        </button>
        <button className="btn btn-primary btn-sm" onClick={handleSave} disabled={isSaving} type="button">
          {isSaving ? 'Menyimpan...' : 'Simpan Perubahan'}
        </button>
      </div>

      {openModal === 'reembed' && (
        <ReembedStatusModal childId={chunk.id} onDone={applyStatus} onClose={() => setOpenModal(null)} />
      )}
      {openModal === 'delete' && (
        <DeleteConfirmModal chunk={chunk} onConfirm={handleDelete} onCancel={() => setOpenModal(null)} />
      )}
    </div>
  );
}
