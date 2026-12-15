'use client';
// Komponen: kolom daftar child chunk pada pohon pengetahuan.

import { AlignLeft, Maximize2 } from 'lucide-react';
import { useAdminStore } from '@/lib/adminStore';
import type { ParentNode } from '@/lib/adminTypes';
import EmbeddingStatusBadge from './EmbeddingStatusBadge';
import EmptyState from './EmptyState';

export default function ChildChunkColumn({ parent, query, onOpenEditor }: {
  parent: ParentNode | null;
  query: string;
  onOpenEditor: (childId: string) => void;
}) {
  const { selectedChildId, selectedParentKey, selectChild } = useAdminStore();

  if (!parent) {
    return (
      <EmptyState icon={AlignLeft} title="Pilih Parent Chunk">
        Silakan pilih salah satu parent chunk di kolom Struktur Dokumen.
      </EmptyState>
    );
  }

  const keyword = query.toLowerCase();
  const children = parent.children.filter(
    (child) => child.title.toLowerCase().includes(keyword) || child.id.toLowerCase().includes(keyword),
  );
  if (children.length === 0) {
    return (
      <EmptyState icon={AlignLeft} title="Tidak ada child chunk">
        Parent ini belum memiliki child chunk atau tidak sesuai kata kunci.
      </EmptyState>
    );
  }

  return children.map((child) => (
    <button
      key={child.id}
      className={`list-item ${selectedChildId === child.id ? 'selected' : ''}`}
      onClick={() => selectChild(child.id, selectedParentKey)}
      type="button"
    >
      <div className="list-item-top">
        <span className="li-id">{child.id.slice(0, 12)}...</span>
        <div className="list-item-actions">
          <div
            className="icon-btn icon-btn-sm"
            title="Buka Editor Penuh"
            onClick={(event) => {
              event.stopPropagation();
              onOpenEditor(child.id);
            }}
          >
            <Maximize2 className="icon-xs" />
          </div>
        </div>
      </div>
      <div className="li-title">{child.title}</div>
      <div className="list-item-top mt-[3px]">
        <div className="li-sub">Hal. {child.pages}</div>
        <EmbeddingStatusBadge status={child.embedding_status} />
      </div>
    </button>
  ));
}
