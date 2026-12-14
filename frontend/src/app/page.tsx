'use client';
// Halaman beranda; mengarahkan ke chat atau login.

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { getValidToken } from '@/lib/auth';

export default function Home() {
  const router = useRouter();

  useEffect(() => {
    // Bila server tidak bisa dihubungi, halaman login yang menampilkan keterangannya.
    getValidToken()
      .catch(() => null)
      .then((token) => router.replace(token ? '/chat' : '/login'));
  }, [router]);

  return <div className="page-loading"><div className="spinner" /></div>;
}
