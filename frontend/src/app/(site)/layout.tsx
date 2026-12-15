'use client';
// Tata letak area situs mahasiswa (sidebar dan navigasi).

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import ServiceStatusNotice from '@/components/ServiceStatusNotice';
import DocumentPanel from '@/components/site/DocumentPanel';
import { BottomNav, MobileTopbar } from '@/components/site/MobileNav';
import Sidebar from '@/components/site/Sidebar';
import { getValidToken, logout } from '@/lib/auth';
import { BackendUnavailableError } from '@/lib/backendAvailability';
import { useAppStore } from '@/lib/store';

const MOBILE_WIDTH = 768;

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [authStatus, setAuthStatus] = useState<'checking' | 'unavailable' | 'ready'>('checking');
  const isDocPanelOpen = useAppStore((state) => state.isDocPanelOpen);
  const setSidebarOpen = useAppStore((state) => state.setSidebarOpen);
  const resetSession = useAppStore((state) => state.resetSession);

  // Halaman baru ditampilkan setelah token dipastikan berlaku.
  useEffect(() => {
    if (authStatus !== 'checking') return;
    getValidToken()
      .then((token) => (token ? setAuthStatus('ready') : logout()))
      .catch((error) => {
        if (error instanceof BackendUnavailableError) setAuthStatus('unavailable');
        else logout();
      });
  }, [authStatus]);

  // Di layar HP sidebar menutupi halaman, jadi ditutup sejak awal.
  useEffect(() => {
    if (window.innerWidth < MOBILE_WIDTH) setSidebarOpen(false);
  }, [setSidebarOpen]);

  const closeSidebarOnMobile = () => {
    if (window.innerWidth < MOBILE_WIDTH) setSidebarOpen(false);
  };

  const startNewChat = () => {
    resetSession();
    router.push('/chat');
    closeSidebarOnMobile();
  };

  if (authStatus !== 'ready') {
    return (
      <div className="page-loading">
        <div className="service-notice-session">
          <ServiceStatusNotice status={authStatus} onRetry={() => setAuthStatus('checking')} />
        </div>
      </div>
    );
  }

  return (
    <div className="app">
      <Sidebar onNewChat={startNewChat} onNavigate={closeSidebarOnMobile} />
      <main className={`main-panel ${isDocPanelOpen ? 'doc-open' : ''}`}>
        <MobileTopbar onNewChat={startNewChat} />
        {children}
        <BottomNav />
      </main>
      <DocumentPanel />
    </div>
  );
}
