/** Pesan galat yang bisa ditampilkan; `fallback` dipakai bila yang dilempar bukan Error. */
export const errorMessage = (error: unknown, fallback = 'Terjadi kesalahan.') =>
  error instanceof Error ? error.message : fallback;
