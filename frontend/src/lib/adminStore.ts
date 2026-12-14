// State global dasbor admin (pohon pengetahuan dan chunk terpilih).
import { create } from 'zustand';
import { getKnowledgeTree } from './adminApi';
import type { EmbeddingStatus, KnowledgeTreeResponse } from './adminTypes';
import { removeChunk, setChunkStatus } from './knowledgeTree';

interface AdminState {
  tree: KnowledgeTreeResponse | null;
  selectedChildId: string | null;
  selectedParentKey: string | null;

  fetchTree: () => Promise<void>;
  selectChild: (childId: string | null, parentKey: string | null) => void;
  setChunkStatus: (childId: string, status: EmbeddingStatus) => void;
  removeChunk: (childId: string, parentDeleted: boolean) => void;
}

export const useAdminStore = create<AdminState>((set) => ({
  tree: null,
  selectedChildId: null,
  selectedParentKey: null,

  fetchTree: async () => {
    try {
      set({ tree: await getKnowledgeTree() });
    } catch (error) {
      console.error('Gagal memuat struktur dokumen:', error);
      set({ tree: null });
    }
  },

  selectChild: (selectedChildId, selectedParentKey) => set({ selectedChildId, selectedParentKey }),

  setChunkStatus: (childId, status) =>
    set(({ tree }) => ({ tree: tree && setChunkStatus(tree, childId, status) })),

  removeChunk: (childId, parentDeleted) =>
    set(({ tree, selectedChildId }) => ({
      tree: tree && removeChunk(tree, childId, parentDeleted),
      ...(selectedChildId === childId && { selectedChildId: null, selectedParentKey: null }),
    })),
}));
