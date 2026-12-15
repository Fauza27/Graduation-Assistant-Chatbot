'use client';
// Komponen: kolom pohon pengetahuan (dokumen dan parent).

import { useState } from 'react';
import { Bookmark, ChevronRight, FileStack, FileText } from 'lucide-react';
import { useAdminStore } from '@/lib/adminStore';
import type { ChapterNode, DocumentNode } from '@/lib/adminTypes';
import { countChildren, countParents, documentKey, parentKey } from '@/lib/knowledgeTree';
import EmptyState from './EmptyState';

/** Daftar bertingkat dokumen > bab > parent chunk yang bisa dibuka-tutup dan dicari. */
export default function KnowledgeTreeColumn({ query }: { query: string }) {
  const { tree, selectedParentKey, selectChild } = useAdminStore();
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  if (!tree) {
    return (
      <EmptyState icon={FileStack} title="Belum ada data">
        Knowledge base saat ini kosong atau sedang dimuat.
      </EmptyState>
    );
  }

  const keyword = query.trim().toLowerCase();
  // Saat mencari, semua tingkat yang cocok langsung terbuka.
  const isOpen = (key: string) => keyword !== '' || Boolean(expanded[key]);
  const toggle = (key: string) => setExpanded((current) => ({ ...current, [key]: !current[key] }));

  return tree.documents
    .map((doc) => ({ doc, docKey: documentKey(doc), chapters: matchingChapters(doc, keyword) }))
    .filter(({ chapters }) => !keyword || chapters.length > 0)
    .map(({ doc, docKey, chapters }) => (
      <div key={docKey} className="tree-doc depth-1">
        <button className="tree-row" type="button" onClick={() => toggle(docKey)}>
          <Chevron isOpen={isOpen(docKey)} />
          <div className="row-icon"><FileText /></div>
          <div className="tlabel">{doc.source} ({doc.domain})</div>
          <ChunkCount chapters={doc.chapters} />
        </button>

        {isOpen(docKey) && (
          <div className="tree-children">
            {chapters.map((chapter) => {
              const chapterKey = `${docKey}-${chapter.section}`;
              return (
                <div key={chapterKey} className="tree-doc depth-2">
                  <button className="tree-row" type="button" onClick={() => toggle(chapterKey)}>
                    <Chevron isOpen={isOpen(chapterKey)} />
                    <div className="row-icon row-icon-muted"><Bookmark /></div>
                    <div className="tlabel">{chapter.section}</div>
                    <ChunkCount chapters={[chapter]} />
                  </button>

                  {isOpen(chapterKey) && (
                    <div className="tree-children">
                      {chapter.parents.map((parent) => {
                        const key = parentKey(docKey, chapter.section, parent.parent_id);
                        return (
                          <div key={key} className="tree-doc depth-3">
                            <button
                              className={`tree-row ${selectedParentKey === key ? 'selected' : ''}`}
                              type="button"
                              onClick={() => selectChild(null, key)}
                            >
                              <div className="row-icon"><FileStack /></div>
                              <div className="tlabel" title={parent.title}>{parent.title}</div>
                              <div className="tcount">{parent.children.length} child</div>
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    ));
}

/** Bab yang memuat parent chunk cocok, hanya dengan parent yang cocok itu. */
function matchingChapters(doc: DocumentNode, keyword: string): ChapterNode[] {
  return doc.chapters
    .map((chapter) => ({
      ...chapter,
      parents: chapter.parents.filter((parent) =>
        `${doc.domain} ${doc.source} ${chapter.section} ${parent.title}`.toLowerCase().includes(keyword)),
    }))
    .filter((chapter) => chapter.parents.length > 0);
}

const Chevron = ({ isOpen }: { isOpen: boolean }) => (
  <ChevronRight className={`icon-sm chev ${isOpen ? 'rot' : ''}`} />
);

const ChunkCount = ({ chapters }: { chapters: ChapterNode[] }) => (
  <div className="tcount">{countParents(chapters)} parent | {countChildren(chapters)} child</div>
);
