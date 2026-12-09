// Membandingkan isian editor chunk dengan versi yang terakhir tersimpan di server.

export interface ChunkFields {
  title: string;
  pages: string;
  content: string;
}

/**
 * Kolom yang berbeda dari versi tersimpan. `saved` harus diperbarui setiap kali
 * penyimpanan berhasil; jika tidak, mengetik ulang teks lama dianggap
 * "tidak ada perubahan" dan suntingan yang sudah tersimpan tidak bisa dibatalkan.
 */
export function changedFields(draft: ChunkFields, saved: ChunkFields): Partial<ChunkFields> {
  const updates: Partial<ChunkFields> = {};
  if (draft.title !== saved.title) updates.title = draft.title;
  if (draft.pages !== saved.pages) updates.pages = draft.pages;
  if (draft.content !== saved.content) updates.content = draft.content;
  return updates;
}
