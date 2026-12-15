'use client';
// Komponen: sidebar navigasi dasbor admin.

import { useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { Activity, BookOpen, ChevronUp, ClipboardList, Database, LogOut, X } from 'lucide-react';
import BrandMark from '@/components/BrandMark';
import { adminLogout, getAdminInfo } from '@/lib/adminAuth';

const DASHBOARD = '/admin/dashboard';
const MENU = [
  { href: DASHBOARD, label: 'Kelola Knowledge Base', icon: Database },
  { href: `${DASHBOARD}/pedoman`, label: 'Versi Pedoman', icon: BookOpen },
  { href: `${DASHBOARD}/monitoring`, label: 'Monitoring', icon: Activity },
  { href: `${DASHBOARD}/research`, label: 'Penelaahan Pertanyaan', icon: ClipboardList },
];

export default function AdminSidebar({ onCloseMobile }: { onCloseMobile?: () => void }) {
  const router = useRouter();
  const pathname = usePathname();
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const name = getAdminInfo()?.full_name;
  // Halaman sunting chunk termasuk bagian Knowledge Base.
  const activeHref = pathname.startsWith(`${DASHBOARD}/chunks/`) ? DASHBOARD : pathname;

  const handleLogout = () => {
    adminLogout();
    router.push('/admin/login');
  };

  return (
    <>
      <div className="sidebar-header">
        <BrandMark />
        <div className="brand-text">
          <div className="b1">STMIK</div>
          <div className="b2">WIDYA CIPTA DHARMA</div>
        </div>
        {onCloseMobile && (
          <button className="icon-btn sidebar-close" onClick={onCloseMobile} aria-label="Tutup menu">
            <X className="icon-sm" />
          </button>
        )}
      </div>

      <nav className="sidebar-nav">
        {MENU.map(({ href, label, icon: Icon }) => (
          <button
            key={href}
            className={`nav-item ${activeHref === href ? 'active' : ''}`}
            type="button"
            onClick={() => {
              router.push(href);
              onCloseMobile?.();
            }}
          >
            <Icon className="icon" />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      <div className="sidebar-footer">
        <button className="nav-item nav-item-danger" onClick={handleLogout} type="button">
          <LogOut className="icon" />
          <span>Logout</span>
        </button>
        <div className="relative">
          <button
            className="profile-card"
            type="button"
            aria-haspopup="true"
            aria-expanded={isProfileOpen}
            onClick={() => setIsProfileOpen(!isProfileOpen)}
          >
            <div className="profile-avatar">{(name || 'AD').slice(0, 2).toUpperCase()}</div>
            <div className="profile-meta">
              <div className="name">{name || 'Administrator'}</div>
              <div className="role">Administrator</div>
            </div>
            <ChevronUp className="icon-sm" />
          </button>
          <div className={`profile-dropdown ${isProfileOpen ? 'show' : ''}`}>
            <button type="button" onClick={handleLogout}>
              <LogOut className="icon-sm" />
              <span>Keluar</span>
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
