'use client';
// Halaman utama dasbor admin (pengelolaan pengetahuan).

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { Bell } from 'lucide-react';
import ChildChunkColumn from '@/components/admin/ChildChunkColumn';
import ChunkDetailPanel from '@/components/admin/ChunkDetailPanel';
import EmptyState from '@/components/admin/EmptyState';
import KnowledgeTreeColumn from '@/components/admin/KnowledgeTreeColumn';
import SearchInput from '@/components/admin/SearchInput';
import StatGrid from '@/components/admin/StatGrid';
import { useAdminStore } from '@/lib/adminStore';
import { findParent } from '@/lib/knowledgeTree';

export default function AdminDashboardPage() {
  const router = useRouter();
  const { tree, selectedParentKey } = useAdminStore();
  const [treeQuery, setTreeQuery] = useState('');
  const [childQuery, setChildQuery] = useState('');
  const [isNotifOpen, setIsNotifOpen] = useState(false);

  return (
    <div className="admin-view">
      <header className="main-header">
        <div className="main-header-titles"><h2>Kelola Knowledge Base</h2></div>
        <div className="notif-wrap">
          <button
            className="icon-btn"
            aria-label="Notifikasi"
            type="button"
            onClick={() => setIsNotifOpen(!isNotifOpen)}
          >
            <Bell className="icon" />
            <span className="notif-dot" />
          </button>
          <div className={`notif-dropdown ${isNotifOpen ? 'show' : ''}`}>
            <div className="notif-dropdown-head">Notifikasi</div>
            <EmptyState icon={Bell} title="Belum ada notifikasi">
              Pemberitahuan sistem akan muncul di sini.
            </EmptyState>
          </div>
        </div>
      </header>

      <div className="content-scroll">
        {tree && <StatGrid summary={tree.summary} />}

        <div className="kb-browser">
          <div className="kb-columns">
            <div className="kb-col">
              <div className="kb-col-head">
                <div className="kb-col-head-top">
                  <span className="step-chip">1</span>
                  <h3>Struktur Dokumen</h3>
                </div>
                <p className="kb-col-hint">Pilih dokumen, lalu parent chunk di dalamnya.</p>
                <SearchInput value={treeQuery} onChange={setTreeQuery} placeholder="Cari dokumen, bab, atau parent…" />
              </div>
              <div className="kb-col-body"><KnowledgeTreeColumn query={treeQuery} /></div>
            </div>

            <div className="kb-col">
              <div className="kb-col-head">
                <div className="kb-col-head-top">
                  <span className="step-chip">2</span>
                  <h3>Child Chunk</h3>
                </div>
                <p className="kb-col-hint">Isi dari parent chunk yang sedang dipilih.</p>
                <SearchInput value={childQuery} onChange={setChildQuery} placeholder="Cari child chunk…" />
              </div>
              <div className="kb-col-body">
                <ChildChunkColumn
                  parent={findParent(tree, selectedParentKey)}
                  query={childQuery}
                  onOpenEditor={(id) => router.push(`/admin/dashboard/chunks/${id}`)}
                />
              </div>
            </div>
          </div>

          <ChunkDetailPanel />
        </div>
      </div>
    </div>
  );
}
