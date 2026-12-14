'use client';
// Komponen: sidebar navigasi area mahasiswa.

import { useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { ChevronDown, Clock, File, LogOut, Plus, User, X } from 'lucide-react';
import BrandMark from '@/components/BrandMark';
import { logout } from '@/lib/auth';
import { DOCUMENTS } from '@/lib/documentSources';
import { useAppStore } from '@/lib/store';

export default function Sidebar({ onNewChat, onNavigate }: {
  onNewChat: () => void;
  /** Dipanggil setelah sebuah menu dipilih, agar sidebar menutup di HP. */
  onNavigate: () => void;
}) {
  const pathname = usePathname();
  const [isDocListOpen, setIsDocListOpen] = useState(true);
  const isSidebarOpen = useAppStore((state) => state.isSidebarOpen);
  const setSidebarOpen = useAppStore((state) => state.setSidebarOpen);
  const isDocPanelOpen = useAppStore((state) => state.isDocPanelOpen);
  const activeDoc = useAppStore((state) => state.activeDoc);
  const openDocument = useAppStore((state) => state.openDocument);

  return (
    <>
      <aside className={`sidebar ${isSidebarOpen ? 'open' : 'collapsed'}`}>
        <div className="sidebar-header">
          <BrandMark />
          <div className="brand-text">
            <div className="b1">STMIK</div>
            <div className="b2">WIDYA CIPTA DHARMA</div>
          </div>
          <button
            className="icon-btn sidebar-close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Tutup Sidebar"
            title="Tutup Sidebar"
          >
            <X className="icon" />
          </button>
        </div>

        <button className="btn-primary" onClick={onNewChat}>
          <Plus className="icon-sm" />
          Chat Baru
        </button>

        <nav className="sidebar-nav">
          <Link
            href="/riwayat"
            className={`nav-item ${pathname === '/riwayat' ? 'active' : ''}`}
            onClick={onNavigate}
          >
            <Clock className="icon" />
            Riwayat Chat
          </Link>

          <div className="nav-section">
            <button
              className={`nav-section-header ${isDocListOpen ? '' : 'collapsed'}`}
              onClick={() => setIsDocListOpen(!isDocListOpen)}
              aria-expanded={isDocListOpen}
              aria-label="Toggle Dokumen Panduan"
            >
              DOKUMEN PANDUAN
              <ChevronDown className="icon-sm" />
            </button>
            {isDocListOpen && (
              <div className="nav-section-list">
                {DOCUMENTS.map((doc) => (
                  <button
                    key={doc.id}
                    className={`doc-item ${isDocPanelOpen && activeDoc === doc.fileUrl ? 'active' : ''}`}
                    onClick={() => {
                      openDocument(doc.fileUrl);
                      onNavigate();
                    }}
                    title={doc.title}
                  >
                    <span className="doc-icon"><File /></span>
                    <span className="truncate">{doc.title}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </nav>

        <div className="sidebar-footer">
          <Link
            href="/profil"
            className={`nav-item ${pathname === '/profil' ? 'active' : ''}`}
            onClick={onNavigate}
          >
            <User className="icon" />
            Profil
          </Link>
          <button className="nav-item" onClick={logout}>
            <LogOut className="icon" />
            Logout
          </button>
        </div>
      </aside>
      <div className={`sidebar-overlay ${isSidebarOpen ? 'show' : ''}`} onClick={() => setSidebarOpen(false)} />
    </>
  );
}
