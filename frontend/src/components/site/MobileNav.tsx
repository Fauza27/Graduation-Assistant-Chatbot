'use client';
// Komponen: bilah atas dan navigasi bawah untuk layar ponsel.

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Clock, Menu, MessageCircle, MessageCirclePlus, Trash2, User } from 'lucide-react';
import { useAppStore } from '@/lib/store';
import { useDeleteConversation } from '@/lib/useDeleteConversation';

const TITLES: Record<string, string> = { '/riwayat': 'Riwayat Chat', '/profil': 'Profil' };

const TABS = [
  { href: '/chat', label: 'Chat', icon: MessageCircle },
  { href: '/riwayat', label: 'Riwayat', icon: Clock },
  { href: '/profil', label: 'Profil', icon: User },
];

/** Baris atas pada layar HP. */
export function MobileTopbar({ onNewChat }: { onNewChat: () => void }) {
  const pathname = usePathname();
  const isSidebarOpen = useAppStore((state) => state.isSidebarOpen);
  const toggleSidebar = useAppStore((state) => state.toggleSidebar);
  const hasMessages = useAppStore((state) => state.messages.length > 0);
  const deleteConversation = useDeleteConversation();

  return (
    <div className="mobile-topbar">
      <button className="icon-btn" onClick={toggleSidebar} aria-label={isSidebarOpen ? 'Tutup Menu' : 'Buka Menu'}>
        <Menu className="icon" />
      </button>
      <h1>{TITLES[pathname] ?? 'Asisten WCD'}</h1>
      <div className="flex items-center gap-1">
        {pathname === '/chat' && hasMessages && (
          <button
            className="icon-btn icon-btn-danger"
            onClick={deleteConversation}
            aria-label="Hapus Percakapan"
            title="Hapus Percakapan"
          >
            <Trash2 className="icon-sm" />
          </button>
        )}
        <button className="icon-btn" onClick={onNewChat} aria-label="Chat Baru" title="Chat Baru">
          <MessageCirclePlus className="icon" />
        </button>
      </div>
    </div>
  );
}

/** Navigasi bawah pada layar HP. */
export function BottomNav() {
  const pathname = usePathname();
  return (
    <nav className="bottom-nav">
      <div className="bottom-nav-inner">
        {TABS.map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className={`bn-item ${pathname === href ? 'active' : ''}`}>
            <Icon />
            <span>{label}</span>
          </Link>
        ))}
      </div>
    </nav>
  );
}
