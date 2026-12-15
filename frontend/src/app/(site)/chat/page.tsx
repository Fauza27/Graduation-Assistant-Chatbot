'use client';
// Halaman chat utama mahasiswa.

import { useEffect, useRef, useState } from 'react';
import { ArrowDown, FileText, MessageSquarePlus, Send } from 'lucide-react';
import BotMessage from '@/components/chat/BotMessage';
import ConversationMenu from '@/components/chat/ConversationMenu';
import ServiceStatusNotice, { useServiceStatus } from '@/components/ServiceStatusNotice';
import PageHeader from '@/components/site/PageHeader';
import { sendChatMessage } from '@/lib/api';
import { BackendUnavailableError } from '@/lib/backendAvailability';
import { resolveCitationUrl } from '@/lib/documentSources';
import { errorMessage } from '@/lib/errors';
import { useAppStore } from '@/lib/store';
import type { CitationSource } from '@/lib/store';

const MIN_LENGTH = 3;
const MAX_LENGTH = 500;

const QUICK_SUGGESTIONS = [
  { label: 'Syarat judul Skripsi', question: 'Apa saja syarat pengajuan judul Skripsi?' },
  { label: 'Syarat pendaftaran KKP', question: 'Apa syarat pendaftaran KKP?' },
  { label: 'Jalur Non Skripsi', question: 'Apa ketentuan Jalur Lulus Non Skripsi?' },
];

export default function ChatPage() {
  const sessionId = useAppStore((state) => state.session_id);
  const messages = useAppStore((state) => state.messages);
  const hasHydrated = useAppStore((state) => state.hasHydrated);
  const addMessage = useAppStore((state) => state.addMessage);
  const resetSession = useAppStore((state) => state.resetSession);
  const openDocument = useAppStore((state) => state.openDocument);

  const [input, setInput] = useState('');
  const [inputError, setInputError] = useState('');
  const [notice, setNotice] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [showScrollButton, setShowScrollButton] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const { status, check, markUnavailable } = useServiceStatus();
  const isEmpty = messages.length === 0;
  const canSend = !isLoading && status === 'ready';

  useEffect(() => {
    if (hasHydrated && !sessionId) resetSession();
  }, [hasHydrated, sessionId, resetSession]);

  // Gulir ke bawah saat ada pesan baru atau jawaban sedang disusun.
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages, isLoading]);

  const updateScrollButton = () => {
    if (!scrollRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = scrollRef.current;
    setShowScrollButton(!isEmpty && scrollHeight - scrollTop - clientHeight > 140);
  };

  const sendQuestion = async (text: string) => {
    const question = text.trim();
    if (!question || !sessionId || !canSend) return;
    if (question.length < MIN_LENGTH || question.length > MAX_LENGTH) {
      setInputError(`Pertanyaan harus terdiri dari ${MIN_LENGTH} sampai ${MAX_LENGTH} karakter.`);
      return;
    }
    // Jawaban yang datang setelah pengguna berpindah percakapan diabaikan.
    const isSameSession = () => useAppStore.getState().session_id === sessionId;

    setInputError('');
    setInput('');
    addMessage({ role: 'user', text: question });
    setIsLoading(true);
    try {
      const response = await sendChatMessage(question, sessionId);
      if (response.error) console.warn('Pemberitahuan layanan chat:', response.error);
      if (isSameSession()) {
        addMessage({ role: 'bot', text: response.answer || '...', sources: response.sources });
      }
    } catch (error) {
      if (!isSameSession()) return;
      if (error instanceof BackendUnavailableError) {
        markUnavailable();
        setInputError('Pengiriman pesan belum dapat dikonfirmasi. Periksa riwayat chat sebelum mengirim ulang.');
      } else {
        addMessage({ role: 'bot', text: `**Error:** ${errorMessage(error, 'Gagal terhubung ke server.')}` });
      }
    } finally {
      setIsLoading(false);
    }
  };

  const openSource = (source: CitationSource | string) => {
    const url = resolveCitationUrl(source);
    if (url) openDocument(url);
    else setNotice('Panduan sumber ini belum dapat dikenali. Pilih dokumen melalui daftar panduan.');
  };

  if (!hasHydrated) return <div className="page-loading"><div className="spinner" /></div>;

  return (
    <>
      <PageHeader title="Chat"><ConversationMenu /></PageHeader>

      <section id="view-chat" className={`view active ${isEmpty ? 'chat-empty' : ''}`}>
        <div className="chat-scroll" ref={scrollRef} onScroll={updateScrollButton}>
          <div className="chat-inner">
            {isEmpty && (
              <div className="empty-state">
                <div className="empty-badge"><MessageSquarePlus /></div>
                <h3 className="h3">Mulai percakapan baru</h3>
                <p className="body2">Tanyakan apa saja seputar PI, KKP, Skripsi, atau Jalur Lulus Non Skripsi.</p>
              </div>
            )}
            {messages.map((message, index) => message.role === 'user' ? (
              <div key={index} className="msg-row user">
                <div className="msg-col"><div className="bubble">{message.text}</div></div>
              </div>
            ) : (
              <BotMessage
                key={index}
                message={message}
                onOpenSource={openSource}
                onCopyError={() =>
                  setNotice('Jawaban belum bisa disalin otomatis. Pilih dan salin teks jawaban secara manual.')}
              />
            ))}
            {isLoading && (
              <div className="msg-row bot">
                <div className="typing-dots"><div className="dot" /><div className="dot" /><div className="dot" /></div>
              </div>
            )}
          </div>

          {showScrollButton && (
            <button
              type="button"
              className="scroll-bottom-btn show"
              onClick={() => scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })}
              aria-label="Ke pesan terbaru"
            >
              <ArrowDown className="icon-sm" />
            </button>
          )}
        </div>

        <div className="composer">
          <div className="composer-inner">
            <ServiceStatusNotice status={status} onRetry={check} />
            <div className="input-field">
              <input
                id="chat-input"
                type="text"
                value={input}
                onChange={(event) => {
                  setInput(event.target.value);
                  setInputError('');
                }}
                onKeyDown={(event) => { if (event.key === 'Enter') void sendQuestion(input); }}
                maxLength={MAX_LENGTH}
                aria-label="Pertanyaan untuk chatbot"
                aria-describedby="chat-input-help"
                aria-invalid={Boolean(inputError)}
                placeholder="Ketik pertanyaan Anda..."
                disabled={isLoading}
                autoComplete="off"
              />
              <button
                type="button"
                className="send-btn"
                onClick={() => sendQuestion(input)}
                disabled={!canSend || input.trim().length < MIN_LENGTH}
                aria-label="Kirim Pesan"
              >
                <Send className="icon" />
              </button>
            </div>

            <div className="suggestion-row">
              {QUICK_SUGGESTIONS.map(({ label, question }) => (
                <button
                  key={label}
                  type="button"
                  className="chip"
                  disabled={!canSend}
                  onClick={() => sendQuestion(question)}
                >
                  <FileText className="icon-sm" />
                  {label}
                </button>
              ))}
            </div>

            {notice && <p className="caption composer-hint composer-error" role="alert">{notice}</p>}
            <p
              id="chat-input-help"
              className={`caption composer-hint ${inputError ? 'composer-error' : ''}`}
              role={inputError ? 'alert' : undefined}
            >
              {inputError || (input.length >= MAX_LENGTH - 50
                ? `${input.length}/${MAX_LENGTH} karakter`
                : 'Gunakan pertanyaan yang jelas. Anda juga bisa bertanya lanjutan dalam percakapan yang sama.')}
            </p>
            <p className="caption composer-hint">
              Chatbot dapat membuat kesalahan. Periksa sumber pedoman yang disertakan.
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
