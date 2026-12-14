// Panggilan API admin untuk mengelola versi pedoman.
import { adminFetch } from './adminApi';

export type VersionStatus = 'processing' | 'ready' | 'active' | 'archived' | 'failed';

export interface PedomanVersion {
  version_id: number;
  pedoman_key: string;
  label: string;
  source_pdf: string | null;
  status: VersionStatus;
  page_count: number | null;
  parser: string | null;
  uploaded_at: string;
  activated_at: string | null;
}

export interface VersionChildPreview {
  id: string;
  parent_id: string;
  title: string;
  section: string;
  pages: string[];
  embedding_status: string;
}

export interface VersionDetail {
  version: PedomanVersion;
  children: VersionChildPreview[];
  child_count: number;
}

export interface ParentChunk {
  parent_id: string;
  title: string;
  content: string;
  section: string;
  child_ids: string[];
}

export interface ChildChunk {
  id: string;
  title: string;
  content: string;
  section: string;
  pages?: string[];
  source?: string;
}

export interface ImportPayload {
  pedoman_key: string;
  label: string;
  source_pdf: string;
  page_count?: number | null;
  parents: ParentChunk[];
  children: ChildChunk[];
}

export const getVersions = () =>
  adminFetch<{ versions: PedomanVersion[] }>('/pedoman/versions');

export const getVersionDetail = (versionId: number) =>
  adminFetch<VersionDetail>(`/pedoman/versions/${versionId}`);

export const importVersion = (payload: ImportPayload) =>
  adminFetch<{ version_id: number; status: string; parent_count: number; child_count: number }>(
    '/pedoman/versions/import',
    { method: 'POST', body: JSON.stringify(payload) },
  );

export const activateVersion = (versionId: number) =>
  adminFetch<{ version_id: number; status: string; message: string }>(
    `/pedoman/versions/${versionId}/activate`,
    { method: 'POST' },
  );

export const deleteVersion = (versionId: number) =>
  adminFetch<{ version_id: number; deleted: boolean }>(`/pedoman/versions/${versionId}`, {
    method: 'DELETE',
  });
