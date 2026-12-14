'use client';
// Komponen: panel daftar dokumen panduan.

import { ArrowLeft, ChevronRight, ExternalLink, FileText, X } from 'lucide-react';
import { DOCUMENTS } from '@/lib/documentSources';
import { useAppStore } from '@/lib/store';

/** Panel kanan: daftar buku panduan, atau PDF yang sedang dibuka. */
export default function DocumentPanel() {
  const isOpen = useAppStore((state) => state.isDocPanelOpen);
  const activeDoc = useAppStore((state) => state.activeDoc);
  const setOpen = useAppStore((state) => state.setDocPanelOpen);
  const setActiveDoc = useAppStore((state) => state.setActiveDoc);
  const close = () => setOpen(false);

  return (
    <>
      <aside className={`doc-panel ${isOpen ? 'open' : ''}`}>
        <div className="doc-panel-inner">
          <div className="doc-panel-header">
            {activeDoc ? (
              <button
                className="icon-btn"
                onClick={() => setActiveDoc(null)}
                title="Kembali ke Daftar Dokumen"
                aria-label="Kembali ke Daftar Dokumen"
              >
                <ArrowLeft className="icon" />
              </button>
            ) : (
              <button className="icon-btn mobile-only" onClick={close} aria-label="Tutup Dokumen">
                <ArrowLeft className="icon" />
              </button>
            )}
            <h3 className="h3">Dokumen Panduan</h3>
            <div className="flex gap-1">
              {activeDoc && (
                <a
                  href={activeDoc}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="icon-btn"
                  title="Buka di Tab Baru"
                  aria-label="Buka di Tab Baru"
                >
                  <ExternalLink className="icon-sm" />
                </a>
              )}
              <button className="icon-btn" onClick={close} aria-label="Tutup Dokumen">
                <X className="icon" />
              </button>
            </div>
          </div>

          {activeDoc ? (
            <div className="doc-page-scroll doc-page-viewer">
              <iframe key={activeDoc} src={activeDoc} title="PDF Viewer" />
            </div>
          ) : (
            <div className="doc-page-scroll">
              <p className="body2 doc-list-hint">Pilih dokumen panduan untuk dibaca langsung di sini.</p>
              {DOCUMENTS.map((doc) => (
                <button key={doc.id} className="doc-item doc-list-item" onClick={() => setActiveDoc(doc.fileUrl)}>
                  <span className="doc-icon"><FileText /></span>
                  <span className="body1">{doc.title}</span>
                  <ChevronRight size={20} />
                </button>
              ))}
            </div>
          )}
        </div>
      </aside>
      <div className={`doc-overlay ${isOpen ? 'show' : ''}`} onClick={close} />
    </>
  );
}
