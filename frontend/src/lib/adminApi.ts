// Panggilan API admin: pohon pengetahuan dan penyuntingan chunk.
import { adminLogout, getAdminToken, refreshAdminToken } from './adminAuth';
import type { ChunkDetail, ChunkEditStatus, EditLogStatus, EmbeddingStatus, KnowledgeTreeResponse } from './adminTypes';
import { createAuthorizedFetch } from './authorizedFetch';
import type { ChunkFields } from './chunkDraft';

const authorizedFetch = createAuthorizedFetch({
  getToken: getAdminToken,
  refreshToken: refreshAdminToken,
  logout: adminLogout,
});

export const adminFetch = <T>(path: string, options?: RequestInit) =>
  authorizedFetch<T>(`/api/admin${path}`, options);

export const getKnowledgeTree = () => adminFetch<KnowledgeTreeResponse>('/documents');

export const getChunkDetail = (childId: string) => adminFetch<ChunkDetail>(`/chunks/${childId}`);

export const saveChunk = (childId: string, updates: Partial<ChunkFields>) =>
  adminFetch<{ message: string; embedding_status: EmbeddingStatus }>(`/chunks/${childId}`, {
    method: 'PUT',
    body: JSON.stringify(updates),
  });

export const deleteChunk = (childId: string) =>
  adminFetch<{ message: string; parent_deleted: boolean }>(`/chunks/${childId}`, { method: 'DELETE' });

export const triggerReembed = (childId: string) =>
  adminFetch<{ status: EditLogStatus }>(`/chunks/${childId}/reembed`, { method: 'POST' });

export const getEditStatus = (childId: string) =>
  adminFetch<ChunkEditStatus>(`/chunks/${childId}/edit-status`);
