'use client';
// Halaman riwayat percakapan mahasiswa.

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Clock, MessageSquare, Search, Trash2 } from 'lucide-react';
import PageHeader from '@/components/site/PageHeader';
import { deleteSession, fetchSessionDetails, fetchSessions } from '@/lib/api';
import type { SessionItem } from '@/lib/api';
import { errorMessage } from '@/lib/errors';
import { useAppStore } from '@/lib/store';

const DAY_LABELS = ['Hari Ini', 'Kemarin', 'Lebih Lama'] as const;
type DayLabel = (typeof DAY_LABELS)[number];

function dayLabelOf(date: string): DayLabel {
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  const day = new Date(date).toDateString();
  if (day === new Date().toDateString()) return 'Hari Ini';
  return day === yesterday.toDateString() ? 'Kemarin' : 'Lebih Lama';
}

/** Jam untuk hari ini, "Kemarin", atau tanggal untuk yang lebih lama. */
function formatSessionTime(value: string, label: DayLabel): string {
  const date = new Date(value);
  if (label === 'Hari Ini') return date.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
  if (label === 'Kemarin') return label;
  return isNaN(date.getTime()) ? '' : date.toLocaleDateString('id-ID', { day: 'numeric', month: 'short' });
}

export default function RiwayatPage() {
  const router = useRouter();
  const activeSessionId = useAppStore((state) => state.session_id);
  const openSession = useAppStore((state) => state.openSession);
  const resetSession = useAppStore((state) => state.resetSession);

  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [search, setSearch] = useState('');

  useEffect(() => {
    fetchSessions()
      .then((data) => setSessions(data.sessions))
      .catch((error) => console.error('Gagal mengambil riwayat chat:', error))
      .finally(() => setIsLoading(false));
  }, []);

  const handleOpen = async (id: string) => {
    if (openingId) return;
    setOpeningId(id);
    try {
      const { messages } = await fetchSessionDetails(id);
      openSession(id, messages);
      router.push('/chat');
    } catch (error) {
      console.error('Gagal membuka percakapan:', error);
      alert('Gagal memuat sesi percakapan ini.');
      setOpeningId(null);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm('Apakah Anda yakin ingin menghapus percakapan ini dari riwayat?')) return;
    try {
      await deleteSession(id);
      setSessions((current) => current.filter((session) => session.session_id !== id));
      if (activeSessionId === id) resetSession();
    } catch (error) {
      alert(`Gagal menghapus percakapan: ${errorMessage(error)}`);
    }
  };

  const query = search.trim().toLowerCase();
  const matches = sessions.filter((session) => session.title.toLowerCase().includes(query));
  const groups = DAY_LABELS
    .map((label) => ({ label, items: matches.filter((session) => dayLabelOf(session.last_access) === label) }))
    .filter((group) => group.items.length > 0);

  return (
    <>
      <PageHeader title="Riwayat Chat" />
      <section className="view active">
        <div className="riwayat-body">
          <div className="input-field riwayat-search">
            <Search className="icon" />
            <input
              type="text"
              placeholder="Cari percakapan..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              autoComplete="off"
            />
          </div>

          {isLoading && <div className="spinner mt-10" />}

          {!isLoading && sessions.length === 0 && (
            <div className="empty-state">
              <div className="empty-badge"><Clock /></div>
              <h3 className="h3">Belum Ada Riwayat</h3>
              <p className="body2">Percakapan Anda dengan asisten akan otomatis tersimpan di sini.</p>
            </div>
          )}

          {sessions.length > 0 && matches.length === 0 && (
            <p className="body2 riwayat-no-match">Tidak ada percakapan yang cocok dengan pencarian.</p>
          )}

          {groups.map(({ label, items }) => (
            <div key={label} className="riwayat-group">
              <div className="riwayat-group-label">{label}</div>
              {items.map((session) => (
                <SessionRow
                  key={session.session_id}
                  title={session.title}
                  time={formatSessionTime(session.last_access, label)}
                  isOpening={openingId === session.session_id}
                  onOpen={() => handleOpen(session.session_id)}
                  onDelete={() => handleDelete(session.session_id)}
                />
              ))}
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

function SessionRow({ title, time, isOpening, onOpen, onDelete }: {
  title: string;
  time: string;
  isOpening: boolean;
  onOpen: () => void;
  onDelete: () => void;
}) {
  return (
    <div
      className="riwayat-item cursor-pointer"
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(event) => {
        // Enter pada tombol hapus di dalam baris ini tidak ikut membuka percakapan.
        if (event.key === 'Enter' && event.target === event.currentTarget) onOpen();
      }}
    >
      <div className="doc-icon">{isOpening ? <div className="spinner spinner-sm" /> : <MessageSquare />}</div>
      <div className="riwayat-title">{title}</div>
      <div className="riwayat-time">{time}</div>
      <button
        type="button"
        className="riwayat-delete-btn"
        onClick={(event) => {
          event.stopPropagation();
          onDelete();
        }}
        title="Hapus percakapan ini"
        aria-label="Hapus percakapan ini"
      >
        <Trash2 className="icon-sm" />
      </button>
    </div>
  );
}
