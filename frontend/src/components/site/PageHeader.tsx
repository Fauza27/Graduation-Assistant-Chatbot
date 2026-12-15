'use client';
// Komponen: judul halaman beserta aksinya.

import type { ReactNode } from 'react';
import { Menu } from 'lucide-react';
import { useAppStore } from '@/lib/store';

/** Judul halaman beserta tombol buka-tutup sidebar (laptop dan tablet). */
export default function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  const isSidebarOpen = useAppStore((state) => state.isSidebarOpen);
  const toggleSidebar = useAppStore((state) => state.toggleSidebar);
  const label = isSidebarOpen ? 'Tutup Sidebar' : 'Buka Sidebar';

  return (
    <div className="main-header">
      <button
        type="button"
        className="icon-btn sidebar-toggle-btn"
        onClick={toggleSidebar}
        aria-label={label}
        title={label}
      >
        <Menu className="icon" />
      </button>
      <h2 className="h2">{title}</h2>
      {children}
    </div>
  );
}
