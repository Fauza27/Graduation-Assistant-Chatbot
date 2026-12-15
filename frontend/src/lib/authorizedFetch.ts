// Pembungkus fetch yang menyertakan token dan memperpanjang sesi otomatis.
import { API_BASE_URL } from './apiConfig';

interface Session {
  getToken: () => string | null;
  refreshToken: () => Promise<string | null>;
  logout: () => void;
  request?: (url: string, options: RequestInit) => Promise<Response>;
}

/**
 * Pemanggil API yang menyertakan token, dipakai mahasiswa dan admin. Token yang
 * kosong atau ditolak (401) diperbarui sekali; bila tetap gagal, sesi diakhiri.
 */
export function createAuthorizedFetch({ getToken, refreshToken, logout, request = fetch }: Session) {
  let refreshing: Promise<string | null> | null = null;
  // Beberapa permintaan yang bersamaan berbagi satu pembaruan token.
  const refreshOnce = () => (refreshing ??= refreshToken().finally(() => { refreshing = null; }));

  return async function authorizedFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
    const send = (token: string) => request(`${API_BASE_URL}${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      credentials: 'include',
    });

    let token = getToken() || await refreshOnce();
    let response = token ? await send(token) : null;
    if (response?.status === 401) {
      token = await refreshOnce();
      if (token) response = await send(token);
    }
    if (!response || response.status === 401) {
      logout();
      throw new Error('Sesi kedaluwarsa. Silakan login kembali.');
    }
    if (!response.ok) throw new Error(await readErrorDetail(response));
    return response.json();
  };
}

/** Pesan galat dari FastAPI: `detail` berupa teks, atau daftar galat validasi. */
async function readErrorDetail(response: Response): Promise<string> {
  const { detail } = await response.json().catch(() => ({}));
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map(({ msg }: { msg: string }) => msg.replace(/^Value error,\s*/i, '')).join(', ');
  }
  return `Terjadi kesalahan (Status: ${response.status})`;
}
