-- Buang tabel chat_logs yang tidak terpakai.
--
-- chat_logs hanya pernah ditulis, tidak pernah dibaca kode mana pun. Pertanyaan dan
-- jawaban yang sama sudah tersimpan lengkap di request_metrics (data penelitian).
-- Kode penulisnya (log_chat_interaction) sudah dihapus di sisi aplikasi, jadi tidak
-- ada lagi yang menulis ke tabel ini.
--
-- Aman dijalankan ulang. Tidak menyentuh tabel data penelitian maupun subsistem RAGAS.
BEGIN;

DROP TABLE IF EXISTS public.chat_logs;

INSERT INTO public.app_schema_migrations (version, description)
VALUES ('2026121501', 'Buang tabel chat_logs yang tidak terpakai')
ON CONFLICT (version) DO NOTHING;

NOTIFY pgrst, 'reload schema';
COMMIT;
