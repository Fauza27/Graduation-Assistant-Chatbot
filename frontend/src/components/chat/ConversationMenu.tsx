'use client';
// Komponen: menu aksi untuk sebuah percakapan.

import { useEffect, useRef, useState } from 'react';
import { MoreVertical, Trash2 } from 'lucide-react';
import { useAppStore } from '@/lib/store';
import { useDeleteConversation } from '@/lib/useDeleteConversation';

/** Tombol hapus cepat dan menu titik tiga di kanan judul halaman chat. */
export default function ConversationMenu() {
  const [isOpen, setIsOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const hasMessages = useAppStore((state) => state.messages.length > 0);
  const deleteConversation = useDeleteConversation();

  useEffect(() => {
    if (!isOpen) return;
    const closeOnOutsideClick = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setIsOpen(false);
    };
    document.addEventListener('mousedown', closeOnOutsideClick);
    return () => document.removeEventListener('mousedown', closeOnOutsideClick);
  }, [isOpen]);

  return (
    <div className="ml-auto flex items-center gap-1.5">
      {hasMessages && (
        <button
          type="button"
          className="icon-btn icon-btn-danger"
          onClick={deleteConversation}
          aria-label="Hapus Percakapan"
          title="Hapus Percakapan"
        >
          <Trash2 className="icon-sm" />
        </button>
      )}
      <div className="dropdown" ref={menuRef}>
        <button
          type="button"
          className="icon-btn header-icon-btn"
          onClick={() => setIsOpen(!isOpen)}
          aria-label="Opsi Percakapan"
        >
          <MoreVertical className="icon" />
        </button>
        {isOpen && (
          <div className="dropdown-menu show">
            <button
              type="button"
              className="danger"
              onClick={async () => {
                await deleteConversation();
                setIsOpen(false);
              }}
            >
              <Trash2 className="icon-sm" />
              Hapus Percakapan
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
