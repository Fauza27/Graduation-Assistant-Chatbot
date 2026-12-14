// Daftar dokumen panduan dan pemetaan sitasi ke tautannya.
import type { CitationSource } from './store';

const STORAGE_BASE_URL = 'https://pobgqxhneruhswxedqpf.supabase.co/storage/v1/object/public/panduan-dokumen/';

export const DOCUMENTS = [
  { id: 'pi', title: 'Panduan Penulisan Ilmiah (PI)', fileUrl: `${STORAGE_BASE_URL}panduan-pi.pdf` },
  { id: 'kkp', title: 'Panduan Kuliah Kerja Praktik (KKP)', fileUrl: `${STORAGE_BASE_URL}panduan-kkp.pdf` },
  { id: 'skripsi', title: 'Panduan Skripsi', fileUrl: `${STORAGE_BASE_URL}panduan-skripsi.pdf` },
  { id: 'non-skripsi', title: 'Panduan Non-Skripsi', fileUrl: `${STORAGE_BASE_URL}panduan-non-skripsi.pdf` },
];

// Diperiksa berurutan: "non-skripsi" harus dikenali sebelum "skripsi".
const DOMAIN_PATTERNS: [id: string, pattern: RegExp][] = [
  ['non-skripsi', /non-?skripsi|\bptans-/],
  ['skripsi', /skripsi|\bptas-/],
  ['kkp', /(?:^|-)kkp(?:-|$)|kuliah-kerja/],
  ['pi', /(?:^|-)pi(?:-|$)|penulisan-ilmiah|penulisan-imliah/],
];

const normalize = (value = '') => value.toLowerCase().replace(/[_\s]+/g, '-');

/** Alamat PDF panduan untuk satu sumber, atau null bila panduannya tidak dikenali. */
export function resolveCitationUrl(source: CitationSource | string): string | null {
  const src = typeof source === 'string' ? { title: source } : source;
  const document = findDocument(src);
  if (!document) return null;

  // `pages` adalah nomor halaman tercetak, bukan urutan halaman PDF, jadi
  // #page hanya dipakai bila `pdf_pages` tersedia.
  const page = src.pdf_pages?.find((page) => Number.isInteger(page) && page > 0);
  if (page) return `${document.fileUrl}#page=${page}`;
  const term = src.title || src.section;
  if (!term) return document.fileUrl;
  return `${document.fileUrl}#search=${encodeURIComponent(term.split(' ').slice(0, 8).join(' '))}`;
}

/** Utamakan kolom `domain`; tanpa itu, tebak dari nama sumber, ID, judul, lalu bab. */
function findDocument(src: CitationSource) {
  const explicit = DOCUMENTS.find((doc) => doc.id === normalize(src.domain));
  if (explicit) return explicit;
  for (const label of [src.source, src.parent_id, src.title, src.section].map(normalize)) {
    const match = DOMAIN_PATTERNS.find(([, pattern]) => pattern.test(label));
    if (match) return DOCUMENTS.find((doc) => doc.id === match[0]);
  }
  return undefined;
}
