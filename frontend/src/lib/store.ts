// State global aplikasi mahasiswa (percakapan dan sesi aktif).
import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export interface CitationSource {
  title?: string;
  section?: string;
  parent_id?: string;
  score?: number;
  /** Label halaman tercetak pada buku panduan, misalnya "7" atau "17-19". */
  pages?: (number | string)[];
  domain?: string;
  source?: string;
  pdf_pages?: number[];
}

export interface ChatMessage {
  role: 'user' | 'bot';
  text: string;
  sources?: (CitationSource | string)[];
}

interface AppStore {
  session_id: string | null;
  messages: ChatMessage[];
  /** True setelah percakapan tersimpan selesai dibaca dari browser. */
  hasHydrated: boolean;
  isDocPanelOpen: boolean;
  activeDoc: string | null;
  isSidebarOpen: boolean;

  addMessage: (message: ChatMessage) => void;
  /** Mulai percakapan baru yang masih kosong. */
  resetSession: () => void;
  openSession: (sessionId: string, messages: ChatMessage[]) => void;
  clearConversation: () => void;
  markHydrated: () => void;
  setDocPanelOpen: (isOpen: boolean) => void;
  setActiveDoc: (docUrl: string | null) => void;
  openDocument: (docUrl: string) => void;
  setSidebarOpen: (isOpen: boolean) => void;
  toggleSidebar: () => void;
}

export const useAppStore = create<AppStore>()(
  persist(
    (set) => ({
      session_id: null,
      messages: [],
      hasHydrated: false,
      isDocPanelOpen: false,
      activeDoc: null,
      isSidebarOpen: true,

      addMessage: (message) => set((state) => ({ messages: [...state.messages, message] })),
      resetSession: () => set({ session_id: crypto.randomUUID(), messages: [] }),
      openSession: (session_id, messages) => set({ session_id, messages }),
      clearConversation: () =>
        set({ session_id: null, messages: [], activeDoc: null, isDocPanelOpen: false }),
      markHydrated: () => set({ hasHydrated: true }),

      setDocPanelOpen: (isDocPanelOpen) => set({ isDocPanelOpen }),
      setActiveDoc: (activeDoc) => set({ activeDoc }),
      openDocument: (activeDoc) => set({ isDocPanelOpen: true, activeDoc }),

      setSidebarOpen: (isSidebarOpen) => set({ isSidebarOpen }),
      toggleSidebar: () => set((state) => ({ isSidebarOpen: !state.isSidebarOpen })),
    }),
    {
      name: 'wcd-chat-storage',
      partialize: ({ session_id, messages }) => ({ session_id, messages }),
      onRehydrateStorage: ({ markHydrated }) => markHydrated,
    },
  ),
);
