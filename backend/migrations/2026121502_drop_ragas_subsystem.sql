-- Buang subsistem evaluasi RAGAS secara menyeluruh.
--
-- Mesin RAGAS sudah tidak dipakai: kode agennya sudah dihapus, tidak ada endpoint,
-- view, maupun fungsi yang menunjuk ke tabel-tabel ini. Atas persetujuan pemilik,
-- seluruh tabel evaluasi beserta registri versi dokumennya dibuang.
--
-- Yang TIDAK disentuh: rag_execution_traces (jejak pipeline RAG, masih ditulis
-- monitoring) dan seluruh tabel data penelitian (request_metrics, research_turns,
-- research_participants, conversation_sessions).
--
-- Urutan drop mengikuti foreign key (anak dulu, induk belakangan). Kolom penaut
-- source_document_version_id di child/parent dibuang lebih dulu karena menunjuk ke
-- source_document_versions. Aman dijalankan ulang.
BEGIN;

-- 1. Lepas penaut versi dokumen dari chunk (hanya kolom scaffold, tidak dibaca aplikasi).
ALTER TABLE public.child_documents DROP COLUMN IF EXISTS source_document_version_id;
ALTER TABLE public.parent_documents DROP COLUMN IF EXISTS source_document_version_id;

-- 2. Tabel evaluasi, anak-ke-induk.
DROP TABLE IF EXISTS public.regression_results;
DROP TABLE IF EXISTS public.evaluation_recommendations;
DROP TABLE IF EXISTS public.evaluation_findings;
DROP TABLE IF EXISTS public.evaluation_evidence;
DROP TABLE IF EXISTS public.evaluation_run_cases;
DROP TABLE IF EXISTS public.evaluation_runs;
DROP TABLE IF EXISTS public.evaluation_cases;

-- 3. Registri dokumen sumber RAGAS.
DROP TABLE IF EXISTS public.source_document_versions;
DROP TABLE IF EXISTS public.source_documents;

INSERT INTO public.app_schema_migrations (version, description)
VALUES ('2026121502', 'Buang subsistem evaluasi RAGAS (tabel evaluation_* dan source_document*)')
ON CONFLICT (version) DO NOTHING;

NOTIFY pgrst, 'reload schema';
COMMIT;
