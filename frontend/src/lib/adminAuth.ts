// Autentikasi admin di sisi klien: login, token, dan keluar.
import { API_BASE_URL } from './apiConfig';

const TOKEN_KEY = 'admin_access_token';
const INFO_KEY = 'admin_info';

interface AdminInfo {
  full_name: string;
  username: string;
}

/** Login admin. Mengembalikan pesan galat, atau null bila berhasil. */
export async function adminLogin(username: string, password: string, rememberMe: boolean): Promise<string | null> {
  try {
    const response = await fetch(`${API_BASE_URL}/api/admin/login`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password, remember_me: rememberMe }),
    });
    if (response.status === 401) return 'Username atau password salah.';
    if (!response.ok) return 'Gagal melakukan login. Silakan coba lagi.';

    const data = await response.json();
    clearAdminSession();
    // "Ingat saya" menyimpan sesi setelah browser ditutup; tanpa itu hanya selama tab terbuka.
    const storage = rememberMe ? localStorage : sessionStorage;
    storage.setItem(TOKEN_KEY, data.access_token);
    storage.setItem(INFO_KEY, JSON.stringify(data.admin));
    return null;
  } catch (error) {
    console.error('Admin login error:', error);
    return 'Tidak bisa terhubung ke server.';
  }
}

export const getAdminToken = () => readStored(TOKEN_KEY);

export function getAdminInfo(): AdminInfo | null {
  try {
    return JSON.parse(readStored(INFO_KEY) || 'null');
  } catch {
    return null;
  }
}

export async function refreshAdminToken(): Promise<string | null> {
  const response = await fetch(`${API_BASE_URL}/api/admin/refresh`, { method: 'POST', credentials: 'include' });
  if (!response.ok) return null;
  const { access_token } = await response.json();
  if (typeof access_token !== 'string') return null;

  const storage = localStorage.getItem(TOKEN_KEY) ? localStorage : sessionStorage;
  storage.setItem(TOKEN_KEY, access_token);
  return access_token;
}

export function adminLogout(): void {
  const token = getAdminToken();
  void fetch(`${API_BASE_URL}/api/admin/logout`, {
    method: 'POST',
    credentials: 'include',
    keepalive: true,
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  }).catch(() => undefined);
  clearAdminSession();
}

function readStored(key: string): string | null {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem(key) || sessionStorage.getItem(key);
}

function clearAdminSession(): void {
  for (const storage of [localStorage, sessionStorage]) {
    storage.removeItem(TOKEN_KEY);
    storage.removeItem(INFO_KEY);
  }
}
