// Hook: menghapus satu percakapan beserta konfirmasinya.
import { deleteSession } from './api';
import { errorMessage } from './errors';
import { useAppStore } from './store';

/** Hapus percakapan yang sedang dibuka setelah pengguna mengonfirmasi. */
export function useDeleteConversation() {
  const sessionId = useAppStore((state) => state.session_id);
  const resetSession = useAppStore((state) => state.resetSession);

  return async () => {
    if (!sessionId || !window.confirm('Apakah Anda yakin ingin menghapus percakapan ini?')) return;
    try {
      await deleteSession(sessionId);
      resetSession();
    } catch (error) {
      alert(`Gagal menghapus percakapan: ${errorMessage(error)}`);
    }
  };
}
