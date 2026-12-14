'use client';
// Halaman profil mahasiswa.

import { useEffect, useState } from 'react';
import Image from 'next/image';
import Link from 'next/link';
import { BookOpen, History, LogOut, User } from 'lucide-react';
import PageHeader from '@/components/site/PageHeader';
import { fetchProfile } from '@/lib/api';
import type { UserProfile } from '@/lib/api';
import { logout } from '@/lib/auth';
import { useAppStore } from '@/lib/store';

export default function ProfilPage() {
  const setDocPanelOpen = useAppStore((state) => state.setDocPanelOpen);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [hasFailed, setHasFailed] = useState(false);
  const [isAvatarBroken, setIsAvatarBroken] = useState(false);

  useEffect(() => {
    if (hasFailed) return; // dimuat ulang setelah tombol "Coba Lagi" ditekan
    fetchProfile()
      .then(setProfile)
      .catch((error) => {
        console.error('Gagal memuat profil pengguna:', error);
        setHasFailed(true);
      });
  }, [hasFailed]);

  return (
    <>
      <PageHeader title="Profil" />
      <section className="view active">
        <div className="profil-body">
          {hasFailed && (
            <div className="profil-error">
              <p className="body1">Gagal memuat profil pengguna.</p>
              <button type="button" className="btn-primary" onClick={() => setHasFailed(false)}>Coba Lagi</button>
            </div>
          )}

          {!hasFailed && !profile && <div className="spinner mt-10" />}

          {profile && (
            <>
              <div className="profil-avatar">
                {profile.avatar_url && !isAvatarBroken ? (
                  <Image
                    src={profile.avatar_url}
                    alt="Avatar Mahasiswa"
                    width={68}
                    height={68}
                    className="rounded-full"
                    unoptimized
                    onError={() => setIsAvatarBroken(true)}
                  />
                ) : <User />}
              </div>
              <div className="text-center">
                <div className="profil-name">{profile.nama || 'Mahasiswa STMIK WCD'}</div>
                <div className="profil-meta">{profile.email}</div>
              </div>
              <div className="profil-card">
                <Link href="/riwayat" className="nav-item">
                  <History className="icon" />
                  Riwayat Chat Saya
                </Link>
                <button type="button" className="nav-item" onClick={() => setDocPanelOpen(true)}>
                  <BookOpen className="icon" />
                  Dokumen Panduan
                </button>
                <button type="button" className="nav-item logout-item" onClick={logout}>
                  <LogOut className="icon" />
                  Logout
                </button>
              </div>
            </>
          )}
        </div>
      </section>
    </>
  );
}
