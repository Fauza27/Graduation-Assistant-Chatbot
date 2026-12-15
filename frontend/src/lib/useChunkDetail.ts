// Hook: memuat dan menyunting detail satu chunk.
import { useEffect, useState } from 'react';
import { getChunkDetail } from './adminApi';
import type { ChunkDetail } from './adminTypes';

/** Muat rincian satu child chunk. `detail` null setelah selesai berarti chunk tidak ditemukan. */
export function useChunkDetail(childId: string | null) {
  const [result, setResult] = useState<{ detail: ChunkDetail | null } | null>(null);

  useEffect(() => {
    if (!childId) return;
    let active = true;
    getChunkDetail(childId)
      .catch((error) => {
        console.error('Gagal memuat rincian chunk:', error);
        return null;
      })
      .then((detail) => { if (active) setResult({ detail }); });
    return () => {
      active = false;
      setResult(null);
    };
  }, [childId]);

  return {
    detail: result?.detail ?? null,
    isLoading: childId !== null && result === null,
    updateDetail: (changes: Partial<ChunkDetail>) =>
      setResult((current) => current?.detail ? { detail: { ...current.detail, ...changes } } : current),
  };
}
