'use client';
// Halaman penyuntingan satu chunk pada dasbor admin.

import { use, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { ChevronLeft, ChevronRight, Info, Loader2 } from 'lucide-react';
import ChunkEditForm from '@/components/admin/ChunkEditForm';
import EmbeddingStatusBadge from '@/components/admin/EmbeddingStatusBadge';
import KnowledgeTreeColumn from '@/components/admin/KnowledgeTreeColumn';
import SearchInput from '@/components/admin/SearchInput';
import InfoField from '@/components/InfoField';
import { useAdminStore } from '@/lib/adminStore';
import type { ChunkDetail } from '@/lib/adminTypes';
import { useChunkDetail } from '@/lib/useChunkDetail';

export default function EditChunkPage({ params }: { params: Promise<{ childId: string }> }) {
  const { childId } = use(params);
  const router = useRouter();
  const { tree, fetchTree } = useAdminStore();
  const { detail, isLoading, updateDetail } = useChunkDetail(childId);
  const [treeQuery, setTreeQuery] = useState('');
  const [isInfoOpen, setIsInfoOpen] = useState(false);
  const goBack = () => router.push('/admin/dashboard');

  useEffect(() => {
    if (!tree) void fetchTree();
  }, [tree, fetchTree]);

  if (isLoading) {
    return (
      <div className="admin-view items-center justify-center">
        <Loader2 className="spin" size={40} color="var(--purple-primary)" />
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="admin-view">
        <div className="empty-state">
          <h3>Chunk Tidak Ditemukan</h3>
          <p>Chunk dengan ID {childId} tidak ada atau gagal dimuat.</p>
          <button className="btn btn-primary mt-4" onClick={goBack} type="button">Kembali ke Dashboard</button>
        </div>
      </div>
    );
  }

  return (
    <div className="admin-view">
      <header className="main-header">
        <div className="main-header-titles"><h2>Edit Child Chunk</h2></div>
        <button
          className="icon-btn edit-info-toggle-btn"
          aria-label="Info chunk"
          type="button"
          onClick={() => setIsInfoOpen(!isInfoOpen)}
        >
          <Info className="icon" />
        </button>
      </header>

      <div className="content-scroll flex flex-col">
        <div className="edit-breadcrumb-bar">
          <button className="edit-back" onClick={goBack} type="button">
            <ChevronLeft className="icon-sm" />
            Kembali
          </button>
          {[`${detail.domain} (${detail.source})`, detail.section, detail.parent.title].map((label, index) => (
            <span key={index} className="flex items-center gap-2">
              <button className="crumb" type="button" onClick={goBack}>{label}</button>
              <ChevronRight className="icon-sm text-[var(--gray-400)]" />
            </span>
          ))}
          <span className="crumb current">{detail.id}</span>
        </div>

        <div className="edit-shell">
          <div className="edit-tree-col">
            <div className="kb-col-head">
              <h3 className="edit-tree-title">Struktur Dokumen</h3>
              <SearchInput value={treeQuery} onChange={setTreeQuery} placeholder="Cari dokumen…" />
            </div>
            <div className="kb-col-body"><KnowledgeTreeColumn query={treeQuery} /></div>
          </div>

          <div className="edit-main-col">
            <div className="edit-main-scroll">
              <div className="edit-title-row">
                <div>
                  <h2>{detail.id} — {detail.title}</h2>
                  <p className="caption">Halaman {detail.pages}</p>
                </div>
              </div>
              <ChunkEditForm key={detail.id} chunk={detail} onChange={updateDetail} onDeleted={goBack} layout="full" />
            </div>
          </div>

          {isInfoOpen && <div className="detail-overlay show" onClick={() => setIsInfoOpen(false)} />}
          <ChunkInfo chunk={detail} isOpen={isInfoOpen} />
        </div>
      </div>
    </div>
  );
}

/** Kolom kanan; di tablet dan HP menjadi laci yang dibuka lewat tombol info. */
function ChunkInfo({ chunk, isOpen }: { chunk: ChunkDetail; isOpen: boolean }) {
  return (
    <div className={`edit-info-col ${isOpen ? 'show' : ''}`}>
      <div className="edit-info-head"><h3>Informasi Chunk</h3></div>
      <div className="edit-info-body">
        <InfoField label="Child ID">{chunk.id}</InfoField>
        <InfoField label="Parent Chunk">{chunk.parent.title}</InfoField>
        <InfoField label="Domain">{chunk.domain}</InfoField>
        <InfoField label="Source">{chunk.source}</InfoField>
        <InfoField label="Section">{chunk.section}</InfoField>
        <InfoField label="Pages">{chunk.pages}</InfoField>
        <hr />
        <InfoField label="Status Embedding"><EmbeddingStatusBadge status={chunk.embedding_status} /></InfoField>
        <p className="edit-info-note">
          Terakhir di-embed:{' '}
          {chunk.reembedded_at ? new Date(chunk.reembedded_at).toLocaleString('id-ID') : 'Belum pernah'}
        </p>
      </div>
    </div>
  );
}
