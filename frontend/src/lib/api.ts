// Panggilan API mahasiswa: chat, sesi, dan profil.
import { getAuthToken, logout, refreshAuthToken } from './auth';
import { createAuthorizedFetch } from './authorizedFetch';
import { fetchBackend } from './backendAvailability';
import type { ChatMessage, CitationSource } from './store';

export interface ChatResponse {
  answer: string;
  num_docs: number;
  session_id: string;
  sources: (CitationSource | string)[];
  error?: string | null;
}

export interface SessionItem {
  session_id: string;
  title: string;
  last_access: string;
}

export interface UserProfile {
  nama: string;
  email: string;
  avatar_url: string | null;
}

const authorizedFetch = createAuthorizedFetch({
  getToken: getAuthToken,
  refreshToken: refreshAuthToken,
  logout,
  request: fetchBackend,
});

export const sendChatMessage = (query: string, session_id: string) =>
  authorizedFetch<ChatResponse>('/api/ai/chat', {
    method: 'POST',
    body: JSON.stringify({ query, session_id, channel: 'website' }),
  });

export const fetchSessions = () => authorizedFetch<{ sessions: SessionItem[] }>('/api/sessions');

export const fetchSessionDetails = (id: string) =>
  authorizedFetch<{ messages: ChatMessage[] }>(`/api/sessions/${id}`);

export const deleteSession = (id: string) =>
  authorizedFetch<unknown>(`/api/sessions/${id}`, { method: 'DELETE' });

export const fetchProfile = () => authorizedFetch<UserProfile>('/api/auth/me');
