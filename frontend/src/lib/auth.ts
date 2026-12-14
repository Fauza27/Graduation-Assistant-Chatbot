// Autentikasi mahasiswa di sisi klien: token dan sesi login.
import { jwtDecode } from 'jwt-decode';
import { API_BASE_URL } from './apiConfig';
import { useAppStore } from './store';
import { fetchBackend } from './backendAvailability';

const TOKEN_KEY = 'access_token';

export function getAuthToken(): string | null {
  return typeof window === 'undefined' ? null : localStorage.getItem(TOKEN_KEY);
}

/** Simpan token; percakapan di browser dihapus bila token itu milik akun lain. */
export function setAuthToken(token: string): void {
  const previousOwner = decodeToken(getAuthToken())?.sub;
  if (!previousOwner || previousOwner !== decodeToken(token)?.sub) clearConversation();
  localStorage.setItem(TOKEN_KEY, token);
}

export async function refreshAuthToken(): Promise<string | null> {
  const response = await fetchBackend(`${API_BASE_URL}/api/auth/refresh`, {
    method: 'POST',
    credentials: 'include',
    signal: AbortSignal.timeout(25_000),
  });
  if (!response.ok) return null;
  const { access_token } = await response.json();
  if (typeof access_token !== 'string') return null;
  setAuthToken(access_token);
  return access_token;
}

/** Token yang masih berlaku, diperbarui bila perlu; null berarti harus login lagi. */
export async function getValidToken(): Promise<string | null> {
  const token = getAuthToken();
  const expiresAt = (decodeToken(token)?.exp ?? 0) * 1000;
  return expiresAt > Date.now() ? token : refreshAuthToken();
}

export function logout(): void {
  void fetch(`${API_BASE_URL}/api/auth/logout`, {
    method: 'POST',
    credentials: 'include',
    keepalive: true,
  }).catch(() => undefined);
  localStorage.removeItem(TOKEN_KEY);
  clearConversation();
  window.location.href = '/login';
}

function decodeToken(token: string | null) {
  try {
    return token ? jwtDecode(token) : null;
  } catch {
    return null;
  }
}

function clearConversation(): void {
  useAppStore.getState().clearConversation();
  useAppStore.persist.clearStorage();
}
