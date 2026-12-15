-- Chatbot hanya menjawab dari versi pedoman yang aktif.
--
-- Semua jalur retrieval (hybrid_search, match_child_documents, dsb) membaca dari
-- view public.searchable_knowledge_chunks. Cukup tambahkan saringan versi aktif di
-- view ini; fungsi RPC tidak perlu diubah.
--
-- Untuk data yang ada sekarang saringan ini TIDAK mengubah apa pun: migrasi versi
-- (2026121401) sudah menautkan tiap chunk ke versi aktif buku masing-masing. Chunk
-- dari versi baru yang belum diaktifkan (status selain 'active') otomatis tidak ikut
-- terjawab. Baris tanpa version_id tetap ditampilkan demi keamanan ke belakang.
--
-- Aman dijalankan ulang. Tidak menyentuh tabel data penelitian.
BEGIN;

CREATE OR REPLACE VIEW public.searchable_knowledge_chunks
WITH (security_invoker = true) AS
SELECT id, parent_id, title, content, section, pages, source, metadata, embedding
FROM public.child_documents
WHERE embedding_status = 'success'
  AND (
      version_id IS NULL
      OR version_id IN (SELECT version_id FROM public.pedoman_versions WHERE status = 'active')
  )
UNION ALL
SELECT id, parent_id, searchable_published_title, published_content,
       section, searchable_published_pages, source, metadata, embedding
FROM public.child_documents
WHERE embedding_status IN ('stale', 'processing', 'failed')
  AND published_content IS NOT NULL
  AND searchable_published_title IS NOT NULL
  AND (
      version_id IS NULL
      OR version_id IN (SELECT version_id FROM public.pedoman_versions WHERE status = 'active')
  );

REVOKE ALL ON public.searchable_knowledge_chunks FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.searchable_knowledge_chunks TO service_role;

INSERT INTO public.app_schema_migrations (version, description)
VALUES ('2026121402', 'Retrieval hanya dari versi pedoman aktif')
ON CONFLICT (version) DO NOTHING;

NOTIFY pgrst, 'reload schema';
COMMIT;
