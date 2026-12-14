'use client';
// Halaman login mahasiswa.

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { GoogleLogin, CredentialResponse } from '@react-oauth/google';
import BrandMark from '@/components/BrandMark';
import ServiceStatusNotice, { useServiceStatus } from '@/components/ServiceStatusNotice';
import { API_BASE_URL } from '@/lib/apiConfig';
import { setAuthToken } from '@/lib/auth';
import { BackendUnavailableError, fetchBackend } from '@/lib/backendAvailability';
import { errorMessage } from '@/lib/errors';

export default function LoginPage() {
  const router = useRouter();
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const { status, check, markUnavailable } = useServiceStatus();
  const retried = useRef(false);

  // Server Cloud Run bisa butuh ~30 detik untuk bangun. Cek pertama boleh
  // habis waktu; cek sekali lagi otomatis sebelum menampilkan pesan gagal.
  useEffect(() => {
    if (status === 'unavailable' && !retried.current) {
      retried.current = true;
      check();
    }
  }, [status, check]);

  const handleGoogleSuccess = async ({ credential }: CredentialResponse) => {
    setIsLoading(true);
    setErrorMsg('');
    try {
      const response = await fetchBackend(`${API_BASE_URL}/api/auth/google/verify`, {
        method: 'POST',
        // Jika server masih menyala, request ini menunggu sampai server siap.
        signal: AbortSignal.timeout(60_000),
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_token: credential }),
      });
      if (!response.ok) throw new Error('Gagal login ke server WCD');
      setAuthToken((await response.json()).access_token);
      router.replace('/chat');
    } catch (error) {
      if (error instanceof BackendUnavailableError) {
        markUnavailable();
      } else {
        console.error('Login error:', error);
        setErrorMsg(errorMessage(error, 'Terjadi kesalahan saat login.'));
      }
      setIsLoading(false);
    }
  };

  const handleGoogleError = () => {
    setErrorMsg('Login Google dibatalkan atau gagal.');
    setIsLoading(false);
  };

  return (
    <div className="login-screen">
      <div className="login-blob blob-a" />
      <div className="login-blob blob-b" />
      <div className="login-card">
        <BrandMark className="login-mark" />
        <h1 className="h2">Asisten WCD</h1>
        <p className="body2 login-sub">
          Tanya jawab seputar PI, KKP, Skripsi, dan Jalur Lulus Non Skripsi — khusus mahasiswa STMIK Widya Cipta Dharma.
        </p>

        {errorMsg && <p className="body2 login-error">{errorMsg}</p>}

        <ServiceStatusNotice status={status} onRetry={check} />
        {/* Tombol langsung tampil; server dibangunkan oleh cek status di atas
            selagi mahasiswa memilih akun Google. */}
        <div className="flex min-h-10 justify-center">
          {isLoading ? (
            <div className="spinner" />
          ) : (
            <GoogleLogin
              onSuccess={handleGoogleSuccess}
              onError={handleGoogleError}
              shape="pill"
            />
          )}
        </div>
        <p className="caption login-footnote">Gunakan akun Google Anda untuk masuk.</p>
        <p className="caption login-footnote">
          Website ini digunakan untuk penelitian skripsi. Dengan masuk, Anda setuju pertanyaan dan jawaban
          Anda direkam dan dipakai sebagai data penelitian tanpa nama, NIM, atau email (diganti kode peserta).
          Jika tidak ingin datanya dipakai, hubungi pengelola website agar rekaman Anda dihapus.
        </p>
      </div>
      <p className="caption login-copyright">© 2026 STMIK Widya Cipta Dharma</p>
    </div>
  );
}
