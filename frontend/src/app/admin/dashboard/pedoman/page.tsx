'use client';
// Halaman admin: kelola versi pedoman (impor hasil worker, pratinjau, aktifkan, hapus).

import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { errorMessage } from '@/lib/errors';
import { fmtDateTime } from '@/lib/monitoringUtils';
import {
  activateVersion,
  deleteVersion,
  getVersionDetail,
  getVersions,
  importVersion,
} from '@/lib/pedomanApi';
import type { PedomanVersion, VersionDetail, VersionStatus } from '@/lib/pedomanApi';
import styles from './pedoman.module.css';

const BOOKS = ['SKRIPSI', 'PI', 'KKP', 'NON_SKRIPSI'];
const STATUS_LABEL: Record<VersionStatus, string> = {
  processing: 'Diproses',
  ready: 'Siap ditinjau',
  active: 'Aktif',
  archived: 'Arsip',
  failed: 'Gagal',
};

export default function PedomanVersionsPage() {
  const [versions, setVersions] = useState<PedomanVersion[]>([]);
  const [detail, setDetail] = useState<VersionDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Form impor
  const [book, setBook] = useState(BOOKS[0]);
  const [label, setLabel] = useState('');
  const [sourcePdf, setSourcePdf] = useState('');
  const [parentFile, setParentFile] = useState<File | null>(null);
  const [childFile, setChildFile] = useState<File | null>(null);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function reload() {
    return perform(async () => {
      const { versions: list } = await getVersions();
      setVersions(list);
    });
  }

  useEffect(() => {
    let active = true;
    getVersions()
      .then(({ versions: list }) => { if (active) setVersions(list); })
      .catch(err => { if (active) setError(errorMessage(err)); });
    return () => { active = false; };
  }, []);

  function submitImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!parentFile || !childFile) {
      setError('Pilih berkas parent dan child JSON hasil worker.');
      return;
    }
    void perform(async () => {
      const parents = JSON.parse(await parentFile.text());
      const children = JSON.parse(await childFile.text());
      const result = await importVersion({
        pedoman_key: book,
        label,
        source_pdf: sourcePdf,
        parents,
        children,
      });
      setNotice(
        `Versi ${result.version_id} dibuat: ${result.parent_count} parent, ${result.child_count} child. Tinjau lalu aktifkan.`,
      );
      setLabel('');
      setSourcePdf('');
      setParentFile(null);
      setChildFile(null);
      await reload();
    });
  }

  function preview(versionId: number) {
    void perform(async () => {
      setDetail(await getVersionDetail(versionId));
    });
  }

  function activate(version: PedomanVersion) {
    if (!window.confirm(`Aktifkan "${version.label}"? Versi aktif ${version.pedoman_key} saat ini akan diarsipkan.`)) return;
    void perform(async () => {
      await activateVersion(version.version_id);
      setNotice('Pengaktifan berjalan di latar belakang (embedding). Muat ulang beberapa saat lagi.');
      await reload();
    });
  }

  function remove(version: PedomanVersion) {
    if (!window.confirm(`Hapus "${version.label}" beserta chunk-nya? Tindakan ini tidak bisa dibatalkan.`)) return;
    void perform(async () => {
      await deleteVersion(version.version_id);
      if (detail?.version.version_id === version.version_id) setDetail(null);
      setNotice('Versi dihapus.');
      await reload();
    });
  }

  const byBook = BOOKS.map(key => ({
    key,
    items: versions.filter(v => v.pedoman_key === key),
  })).filter(group => group.items.length > 0);

  return (
    <section className={styles.page}>
      <header className={styles.bar}>
        <h1>Versi Pedoman</h1>
        <button type="button" className="btn btn-outline-gray btn-sm" disabled={busy} onClick={() => void reload()}>
          Muat ulang
        </button>
      </header>
      {error && <p className={styles.error} role="alert">{error}</p>}
      {notice && <p className={styles.notice} role="status">{notice}</p>}

      <section className={styles.panel} aria-label="Impor versi baru">
        <h2>Impor versi baru</h2>
        <p className={styles.hint}>
          Unggah berkas <code>parent_chunks.json</code> dan <code>child_chunks.json</code> hasil worker parsing.
          Versi masuk sebagai &quot;siap ditinjau&quot; dan belum dijawab chatbot sampai diaktifkan.
        </p>
        <form className={styles.form} onSubmit={submitImport}>
          <label>Buku pedoman
            <select className="select" value={book} onChange={e => setBook(e.target.value)}>
              {BOOKS.map(key => <option key={key} value={key}>{key}</option>)}
            </select>
          </label>
          <label>Label versi
            <input className="input" required value={label} placeholder="mis. Panduan Skripsi 2025" onChange={e => setLabel(e.target.value)} />
          </label>
          <label>Nama berkas PDF sumber
            <input className="input" required value={sourcePdf} placeholder="mis. Panduan-Skripsi-2025.pdf" onChange={e => setSourcePdf(e.target.value)} />
          </label>
          <label>Berkas parent JSON
            <input className="input" type="file" accept="application/json,.json" onChange={e => setParentFile(e.target.files?.[0] ?? null)} />
          </label>
          <label>Berkas child JSON
            <input className="input" type="file" accept="application/json,.json" onChange={e => setChildFile(e.target.files?.[0] ?? null)} />
          </label>
          <button className="btn btn-primary" disabled={busy}>Impor versi</button>
        </form>
      </section>

      <section className={styles.panel} aria-label="Daftar versi">
        <h2>Daftar versi</h2>
        {byBook.length === 0 ? <p>Belum ada versi pedoman.</p> : byBook.map(group => (
          <div key={group.key} className={styles.book}>
            <h2>{group.key}</h2>
            <div className={styles.scroll}>
              <table className={styles.table}>
                <thead><tr><th>Label</th><th>Status</th><th>Sumber</th><th>Diunggah</th><th>Tindakan</th></tr></thead>
                <tbody>
                  {group.items.map(version => (
                    <tr key={version.version_id}>
                      <td>{version.label}</td>
                      <td><span className={`${styles.badge} ${styles[version.status]}`}>{STATUS_LABEL[version.status]}</span></td>
                      <td>{version.source_pdf || '—'}</td>
                      <td>{fmtDateTime(version.uploaded_at)}</td>
                      <td>
                        <div className={styles.actions}>
                          <button type="button" className="btn btn-outline-gray btn-sm" disabled={busy} onClick={() => preview(version.version_id)}>Pratinjau</button>
                          {version.status !== 'active' && (
                            <button type="button" className="btn btn-outline btn-sm" disabled={busy} onClick={() => activate(version)}>Aktifkan</button>
                          )}
                          {version.status !== 'active' && (
                            <button type="button" className="btn btn-outline-gray btn-sm" disabled={busy} onClick={() => remove(version)}>Hapus</button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </section>

      {detail && (
        <section className={styles.panel} aria-label="Pratinjau versi">
          <div className={styles.bar}>
            <h2>Pratinjau: {detail.version.label} ({detail.child_count} child)</h2>
            <button type="button" className="btn btn-outline-gray btn-sm" onClick={() => setDetail(null)}>Tutup</button>
          </div>
          <div className={styles.scroll}>
            <table className={styles.table}>
              <thead><tr><th>Judul</th><th>Bagian</th><th>Halaman</th><th>Status embedding</th></tr></thead>
              <tbody>
                {detail.children.map(child => (
                  <tr key={child.id}>
                    <td>{child.title}</td>
                    <td>{child.section}</td>
                    <td>{child.pages.join(', ')}</td>
                    <td>{child.embedding_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </section>
  );
}
