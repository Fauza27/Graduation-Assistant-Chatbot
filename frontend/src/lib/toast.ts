// Notifikasi toast sederhana.
const CHECK_ICON = '<svg class="icon-sm" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>';

/** Pesan singkat di bawah layar selama tiga detik; pesan baru menggantikan yang lama. */
export function showToast(message: string): void {
  document.getElementById('admin-toast')?.remove();
  const toast = document.createElement('div');
  toast.id = 'admin-toast';
  toast.className = 'toast';
  toast.innerHTML = CHECK_ICON;
  toast.append(message); // sebagai teks biasa, bukan HTML
  document.body.append(toast);

  setTimeout(() => toast.classList.add('show'), 10);
  setTimeout(() => toast.classList.remove('show'), 3000);
  setTimeout(() => toast.remove(), 3200);
}
