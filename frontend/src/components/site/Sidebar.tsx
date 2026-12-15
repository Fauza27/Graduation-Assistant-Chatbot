'use client';
// Komponen: sidebar navigasi area mahasiswa.

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { ChevronDown, File, LogOut, MessageSquare, Plus, User, X } from 'lucide-react';
import BrandMark from '@/components/BrandMark';
import { fetchSessionDetails, fetchSessions } from '@/lib/api';
import type { SessionItem } from '@/lib/api';
import { logout } from '@/lib/auth';
import { DOCUMENTS } from '@/lib/documentSources';
import { useAppStore } from '@/lib/store';

const RECENT_LIMIT = 20;

export default function Sidebar({ onNewChat, onNavigate }: {
  onNewChat: () => void;
  /** Dipanggil setelah sebuah menu dipilih, agar sidebar menutup di HP. */
  onNavigate: () => void;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [isDocListOpen, setIsDocListOpen] = useState(true);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const isSidebarOpen = useAppStore((state) => state.isSidebarOpen);
  const setSidebarOpen = useAppStore((state) => state.setSidebarOpen);
  const isDocPanelOpen = useAppStore((state) => state.isDocPanelOpen);
  const activeDoc = useAppStore((state) => state.activeDoc);
  const openDocument = useAppStore((state) => state.openDocument);
  const activeSessionId = useAppStore((state) => state.session_id);
  const openSession = useAppStore((state) => state.openSession);

  // Muat ulang daftar riwayat tiap pindah halaman agar chat baru ikut tampil.
  useEffect(() => {
    let active = true;
    fetchSessions()
      .then((data) => { if (active) setSessions(data.sessions); })
      .catch(() => { if (active) setSessions([]); });
    return () => { active = false; };
  }, [pathname, activeSessionId]);

  const handleOpenSession = async (id: string) => {
    if (openingId) return;
    setOpeningId(id);
    try {
      const { messages } = await fetchSessionDetails(id);
      openSession(id, messages);
      router.push('/chat');
      onNavigate();
    } catch {
      // Biarkan pengguna mencoba lagi; galat sudah tampil di halaman riwayat penuh.
    } finally {
      setOpeningId(null);
    }
  };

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

          <div className="nav-section nav-section-history">
            <div className="nav-section-bar">
              <span>RIWAYAT CHAT</span>
              <Link href="/riwayat" className="nav-section-link" onClick={onNavigate}>
                Lihat semua
              </Link>
            </div>
            <div className="nav-section-list">
              {sessions.length === 0 ? (
                <p className="history-empty">Belum ada percakapan.</p>
              ) : (
                sessions.slice(0, RECENT_LIMIT).map((session) => (
                  <button
                    key={session.session_id}
                    className={`doc-item ${activeSessionId === session.session_id ? 'active' : ''}`}
                    onClick={() => handleOpenSession(session.session_id)}
                    disabled={openingId !== null}
                    title={session.title}
                  >
                    <span className="doc-icon"><MessageSquare /></span>
                    <span className="truncate">{session.title}</span>
                  </button>
                ))
              )}
            </div>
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
