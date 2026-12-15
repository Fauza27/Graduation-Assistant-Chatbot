'use client';
// Komponen: dialog konfirmasi penghapusan chunk.

import { useState } from 'react';
import { Trash2 } from 'lucide-react';
import type { ChunkDetail } from '@/lib/adminTypes';

export default function DeleteConfirmModal({ chunk, onConfirm, onCancel }: {
  chunk: ChunkDetail;
  /** Selesai setelah penghapusan berhasil ataupun gagal. */
  onConfirm: () => Promise<void>;
  onCancel: () => void;
}) {
  const [isDeleting, setIsDeleting] = useState(false);

  const handleConfirm = async () => {
    setIsDeleting(true);
    await onConfirm();
    setIsDeleting(false);
  };

  return (
    <div className="modal-overlay show">
      <div className="modal-card">
        <div className="modal-danger-icon"><Trash2 size={22} /></div>
        <div className="modal-head"><h3>Hapus Child Chunk?</h3></div>
        <p className="modal-sub">
          Apakah Anda yakin ingin menghapus chunk <strong>{chunk.id.slice(0, 12)}... — {chunk.title}</strong>?
          {' '}Tindakan ini tidak dapat dibatalkan.
        </p>
        <div className="modal-actions">
          <button className="btn btn-outline-gray" onClick={onCancel} disabled={isDeleting} type="button">
            Batal
          </button>
          <button className="btn btn-danger-solid" onClick={handleConfirm} disabled={isDeleting} type="button">
            {isDeleting ? 'Menghapus...' : 'Hapus Chunk'}
          </button>
        </div>
      </div>
    </div>
  );
}
