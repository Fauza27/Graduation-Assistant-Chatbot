'use client';
// Komponen: satu balasan bot beserta kartu sumber.

import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Check, Copy, FileText } from 'lucide-react';
import type { ChatMessage, CitationSource } from '@/lib/store';

const MAX_TITLE_LENGTH = 60;

/** Jawaban chatbot: teks markdown, daftar sumber, dan tombol salin. */
export default function BotMessage({ message, onOpenSource, onCopyError }: {
  message: ChatMessage;
  onOpenSource: (source: CitationSource | string) => void;
  onCopyError: () => void;
}) {
  const [isCopied, setIsCopied] = useState(false);
  const sources = message.sources ?? [];

  useEffect(() => {
    if (!isCopied) return;
    const timer = setTimeout(() => setIsCopied(false), 1500);
    return () => clearTimeout(timer);
  }, [isCopied]);

  const copyAnswer = async () => {
    try {
      await navigator.clipboard.writeText(message.text);
      setIsCopied(true);
    } catch {
      onCopyError();
    }
  };

  return (
    <div className="msg-row bot">
      <div className="msg-col">
        <div className="bot-text">
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
              table: ({ children }) => <div className="table-wrap"><table>{children}</table></div>,
            }}
          >
            {message.text}
          </ReactMarkdown>
        </div>

        {sources.length > 0 && (
          <>
            <div className="bubble-label">Sumber Referensi</div>
            <div className="flex flex-col gap-2">
              {sources.map((source, index) => (
                <CitationCard key={index} source={source} onOpen={() => onOpenSource(source)} />
              ))}
            </div>
          </>
        )}

        <div className="msg-actions">
          <button
            type="button"
            className={`msg-action-btn ${isCopied ? 'copied' : ''}`}
            onClick={copyAnswer}
            aria-label="Salin jawaban"
            title={isCopied ? 'Tersalin!' : 'Salin jawaban'}
          >
            {isCopied ? <Check /> : <Copy />}
          </button>
        </div>
      </div>
    </div>
  );
}

function CitationCard({ source, onOpen }: { source: CitationSource | string; onOpen: () => void }) {
  const { title, section, pages }: CitationSource = typeof source === 'string' ? { title: source } : source;
  const label = title || section || 'Sumber Referensi';
  const shortLabel = label.length > MAX_TITLE_LENGTH ? `${label.slice(0, MAX_TITLE_LENGTH)}...` : label;
  const printedPages = (pages ?? []).map((page) => String(page).trim().replace('-', '–')).filter(Boolean).join(', ');
  const pageLabel = printedPages && `hlm. ${printedPages}`;

  return (
    <button
      type="button"
      className="citation-card"
      onClick={onOpen}
      aria-label={`Buka sumber: ${[label, pageLabel].filter(Boolean).join(', ')}`}
    >
      <div className="citation-icon"><FileText /></div>
      <div className="citation-text">
        <div className="citation-title">{shortLabel}</div>
        {pageLabel && <div className="citation-pages">{pageLabel}</div>}
      </div>
    </button>
  );
}
