-- Versi pedoman: tiap unggahan PDF pedoman menjadi satu versi tersendiri.
-- Versi lama tidak dihapus (menjadi riwayat); satu versi per buku ditandai aktif.
-- Hanya versi aktif yang nanti dijawab chatbot (penyaringan retrieval menyusul di tahap 4).
--
-- Aman dijalankan ulang. Migrasi ini hanya menyentuh katalog versi (baru) dan
-- menambah kolom version_id pada parent_documents/child_documents. Tabel data
-- penelitian (conversation_sessions, request_metrics, research_turns,
-- mahasiswa_accounts, dll) TIDAK disentuh.
BEGIN;

-- 1. Katalog versi pedoman
-- ────────────────────────────
CREATE TABLE IF NOT EXISTS public.pedoman_versions (
    version_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pedoman_key  text NOT NULL,          -- buku pedoman lintas versi (memakai nilai domain: PI/KKP/SKRIPSI/NON_SKRIPSI)
    label        text NOT NULL,          -- label manusiawi, mis. "Panduan Skripsi 2024"
    source_pdf   text,                   -- nama berkas PDF asli yang diunggah
    status       text NOT NULL DEFAULT 'processing'
                 CHECK (status IN ('processing', 'ready', 'active', 'archived', 'failed')),
    page_count   integer,
    parser       text,                   -- mesin ekstraksi, mis. "docling"
    parse_stats  jsonb NOT NULL DEFAULT '{}'::jsonb,
    notes        text,
    uploaded_by  uuid REFERENCES public.admin_users(admin_id) ON DELETE SET NULL,
    uploaded_at  timestamptz NOT NULL DEFAULT now(),
    activated_at timestamptz
);

COMMENT ON TABLE public.pedoman_versions IS
    'Katalog versi buku pedoman. Setiap unggahan PDF menjadi satu baris; versi lama disimpan sebagai riwayat.';

-- Arti status:
--   processing : sedang diparse/diproses
--   ready      : selesai diproses, menunggu ditinjau dan diaktifkan admin
--   active     : versi yang dipakai menjawab (maksimal satu per pedoman_key)
--   archived   : versi lama, tetap tersimpan sebagai riwayat
--   failed     : proses gagal

-- Maksimal satu versi aktif per buku pedoman.
CREATE UNIQUE INDEX IF NOT EXISTS pedoman_versions_one_active_per_key
    ON public.pedoman_versions (pedoman_key)
    WHERE status = 'active';

CREATE INDEX IF NOT EXISTS pedoman_versions_key_idx
    ON public.pedoman_versions (pedoman_key);

-- Keamanan: hanya service_role (dipakai backend) yang boleh mengakses.
ALTER TABLE public.pedoman_versions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.pedoman_versions FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON public.pedoman_versions TO service_role;
DROP POLICY IF EXISTS service_manage_pedoman_versions ON public.pedoman_versions;
CREATE POLICY service_manage_pedoman_versions ON public.pedoman_versions
    FOR ALL TO service_role USING (true) WITH CHECK (true);

-- 2. Tautkan chunk ke versinya
-- ────────────────────────────
ALTER TABLE public.parent_documents
    ADD COLUMN IF NOT EXISTS version_id bigint REFERENCES public.pedoman_versions(version_id);
ALTER TABLE public.child_documents
    ADD COLUMN IF NOT EXISTS version_id bigint REFERENCES public.pedoman_versions(version_id);

CREATE INDEX IF NOT EXISTS parent_documents_version_idx ON public.parent_documents (version_id);
CREATE INDEX IF NOT EXISTS child_documents_version_idx ON public.child_documents (version_id);

-- 3. Backfill: bungkus data pedoman manual yang sudah ada sebagai versi aktif pertama tiap buku.
--    Hanya menyentuh baris yang belum punya versi, jadi aman diulang. Isi chunk
--    (judul, konten, embedding, status) tidak diubah, hanya ditandai versinya.
INSERT INTO public.pedoman_versions (pedoman_key, label, status, activated_at, parser, notes)
SELECT
    d.domain,
    'Versi awal ' || d.domain,
    'active',
    now(),
    'manual',
    'Dibuat otomatis saat migrasi untuk membungkus data pedoman manual yang sudah ada sebelum fitur versi.'
FROM (SELECT DISTINCT domain FROM public.parent_documents WHERE version_id IS NULL) AS d
WHERE NOT EXISTS (
    SELECT 1 FROM public.pedoman_versions v WHERE v.pedoman_key = d.domain
);

UPDATE public.parent_documents p
SET version_id = v.version_id
FROM public.pedoman_versions v
WHERE p.version_id IS NULL
  AND v.status = 'active'
  AND v.pedoman_key = p.domain;

UPDATE public.child_documents c
SET version_id = v.version_id
FROM public.pedoman_versions v
WHERE c.version_id IS NULL
  AND v.status = 'active'
  AND v.pedoman_key = c.domain;

INSERT INTO public.app_schema_migrations (version, description)
VALUES ('2026121401', 'Pedoman versioning: katalog versi + tautan version_id pada chunk')
ON CONFLICT (version) DO NOTHING;

NOTIFY pgrst, 'reload schema';
COMMIT;

-- Verifikasi setelah dijalankan (opsional, jalankan terpisah):
--   SELECT pedoman_key, status, label FROM public.pedoman_versions ORDER BY pedoman_key;
--   SELECT domain,
--          count(*) FILTER (WHERE version_id IS NULL) AS tanpa_versi,
--          count(*) AS total
--   FROM public.child_documents GROUP BY domain ORDER BY domain;
