'use client';
// Komponen: kerangka pohon pengetahuan untuk layar ponsel.

import { useState } from 'react';
import type { ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { ArrowLeft, Bookmark, ChevronRight, FileStack, FileText, Layers3, Maximize2 } from 'lucide-react';
import { useAdminStore } from '@/lib/adminStore';
import type { DocumentNode } from '@/lib/adminTypes';
import { countChildren, countParents, documentKey, parentKey } from '@/lib/knowledgeTree';
import { SelectedChunkForm } from './ChunkDetailPanel';

/** Basis pengetahuan di layar HP: daftar dokumen, lalu isi dokumen, lalu rincian chunk. */
export default function MobileKnowledgeShell() {
  const { tree, selectChild } = useAdminStore();
  const [step, setStep] = useState<'documents' | 'structure' | 'detail'>('documents');
  const [docKey, setDocKey] = useState<string | null>(null);
  const doc = tree?.documents.find((item) => documentKey(item) === docKey);

  if (!tree) return null;

  return (
    <div className="admin-mobile-shell">
      {step === 'documents' && (
        <DocumentList
          documents={tree.documents}
          onOpen={(key) => {
            setDocKey(key);
            setStep('structure');
          }}
        />
      )}
      {doc && (
        // Tetap terpasang saat rincian dibuka, supaya posisi gulirnya tidak hilang.
        <div hidden={step !== 'structure'}>
          <DocumentStructure
            doc={doc}
            onBack={() => setStep('documents')}
            onOpen={(childId, key) => {
              selectChild(childId, key);
              setStep('detail');
            }}
          />
        </div>
      )}
      {step === 'detail' && <ChunkDetail onBack={() => setStep('structure')} />}
    </div>
  );
}

function DocumentList({ documents, onOpen }: { documents: DocumentNode[]; onOpen: (docKey: string) => void }) {
  return (
    <div className="admin-mobile-step">
      <TopBar title="Dokumen Panduan" hint="Pilih dokumen, lalu telusuri bab dan child chunk." />
      <div className="admin-mobile-step-scroll">
        <div className="mb-3.5 flex flex-wrap gap-2">
          <span className="status-badge status-info">{documents.length} dokumen</span>
          <span className="status-badge status-success">Langkah 1 dari 3</span>
        </div>
        {documents.map((doc) => (
          <button key={documentKey(doc)} className="mdoc-item" onClick={() => onOpen(documentKey(doc))} type="button">
            <div className="mdoc-icon"><FileText /></div>
            <div className="mdoc-meta">
              <div className="mname">{doc.source}</div>
              <div className="mcount">
                {doc.domain} • {countParents(doc.chapters)} parent • {countChildren(doc.chapters)} child
              </div>
            </div>
            <ChevronRight className="icon-sm chev" />
          </button>
        ))}
      </div>
    </div>
  );
}

function DocumentStructure({ doc, onBack, onOpen }: {
  doc: DocumentNode;
  onBack: () => void;
  onOpen: (childId: string, parentKey: string) => void;
}) {
  const { source, domain, chapters } = doc;
  return (
    <div className="admin-mobile-step">
      <TopBar
        title={source}
        hint={`${domain} • ${chapters.length} bab • ${countParents(chapters)} parent • ${countChildren(chapters)} child`}
        onBack={onBack}
      />
      <div className="admin-mobile-step-scroll">
        <div className="mdoc-banner">
          <div className="mdoc-icon"><Layers3 /></div>
          <div className="mdoc-meta">
            <div className="mname">{source}</div>
            <div className="mcount">Pilih child chunk untuk membuka panel detail.</div>
          </div>
        </div>
        {chapters.map(({ section, parents }) => (
          <div key={section} className="mchapter">
            <div className="mchapter-title"><Bookmark className="icon-sm" />{section}</div>
            {parents.map((parent) => (
              <div key={parent.parent_id} className="mparent">
                <div className="mparent-head">
                  <div className="mname">{parent.title}</div>
                  <div className="mcount">{parent.children.length} child chunk</div>
                </div>
                <div className="p-1.5">
                  {parent.children.map((child) => (
                    <button
                      key={child.id}
                      className="tree-row"
                      onClick={() => onOpen(child.id, parentKey(documentKey(doc), section, parent.parent_id))}
                      type="button"
                    >
                      <div className="row-icon row-icon-plain"><FileStack /></div>
                      <div className="tlabel">{child.title}</div>
                      <ChevronRight className="icon-sm chev" />
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

function ChunkDetail({ onBack }: { onBack: () => void }) {
  const router = useRouter();
  const selectedChildId = useAdminStore((state) => state.selectedChildId);
  return (
    <div className="admin-mobile-step">
      <TopBar title="Detail Chunk" hint="Edit, simpan, lalu re-embed dari sini." onBack={onBack}>
        {selectedChildId && (
          <button
            className="icon-btn"
            onClick={() => router.push(`/admin/dashboard/chunks/${selectedChildId}`)}
            type="button"
            aria-label="Buka Editor Penuh"
          >
            <Maximize2 className="icon" />
          </button>
        )}
      </TopBar>
      <div className="flex flex-wrap gap-2 px-4 pt-3">
        <span className="status-badge status-info">Langkah 3 dari 3</span>
        {selectedChildId && <span className="status-badge status-success">Child dipilih</span>}
      </div>
      <div className="flex min-h-0 flex-1 flex-col"><SelectedChunkForm /></div>
    </div>
  );
}

function TopBar({ title, hint, onBack, children }: {
  title: string;
  hint: string;
  onBack?: () => void;
  children?: ReactNode;
}) {
  return (
    <div className="admin-mobile-topbar">
      {onBack && (
        <button className="icon-btn" onClick={onBack} type="button" aria-label="Kembali">
          <ArrowLeft className="icon" />
        </button>
      )}
      <div className="admin-mobile-title">
        <h2>{title}</h2>
        <p>{hint}</p>
      </div>
      {children}
    </div>
  );
}
