// Bentuk data halaman Monitoring admin, mengikuti backend/src/api/admin_metrics.py.

/** Rentang tanggal WITA, format YYYY-MM-DD, kedua ujung ikut dihitung. */
export interface Period {
  start: string;
  end: string;
}

export type FailureKind = 'quota' | 'model' | 'retrieval' | 'database' | 'timeout' | 'other';
export type ProblemKind = FailureKind | 'unanswered';

export interface Summary {
  total: number;
  failed: Record<FailureKind, number>;
  unanswered: number;
  median_ms: number | null;
}

export interface Problem {
  request_id: string;
  created_at: string;
  channel: string;
  question: string | null;
  kind: ProblemKind;
}

export interface ProblemPage {
  data: Problem[];
  next_offset: number | null;
}

/** Satu bagian panduan. `title` kosong bila bagiannya sudah dihapus dari basis pengetahuan. */
export interface Section {
  parent_id: string;
  title?: string;
  section?: string;
  domain?: string;
}

export interface TopSections {
  top: (Section & { count: number })[];
  never_retrieved: Section[];
  total_sections: number;
}

export interface DomainCount {
  domain: string;
  count: number;
}

// ---- Rincian satu pertanyaan (kolom request_metrics yang ditampilkan) ----

export const PIPELINE_STAGE_KEYS = [
  'stage_validation_ms',
  'stage_session_load_ms',
  'stage_embedding_ms',
  'stage_retrieval_ms',
  'stage_reranking_ms',
  'stage_parent_assembly_ms',
  'stage_generation_ms',
  'stage_db_save_ms',
] as const;

export type StageKey = (typeof PIPELINE_STAGE_KEYS)[number];

export const STAGE_LABELS: Record<StageKey, string> = {
  stage_validation_ms: 'Validation',
  stage_session_load_ms: 'Session Load',
  stage_embedding_ms: 'Query Embedding',
  stage_retrieval_ms: 'Hybrid Retrieval',
  stage_reranking_ms: 'Reranking',
  stage_parent_assembly_ms: 'Parent Assembly',
  stage_generation_ms: 'LLM Generation',
  stage_db_save_ms: 'DB Save',
};

export interface RetrievalDetailItem {
  parent_id: string;
  title: string;
  score: number;
  accepted: boolean;
}

export interface RequestDetail extends Record<StageKey, number | null> {
  request_id: string;
  created_at: string;
  session_id: string | null;
  username: string | null;
  channel: string;
  question: string | null;
  domain_detected: string | null;
  status: 'success' | 'error' | 'quota_rejected';
  error_source: string | null;
  error_type: string | null;
  total_ms: number | null;
  is_no_relevant_doc: boolean;
  input_tokens: number | null;
  output_tokens: number | null;
  llm_cost_usd: number | null;
  embedding_cost_usd: number | null;
  openai_retry_count: number;
  retrieval_detail: RetrievalDetailItem[] | null;
}
