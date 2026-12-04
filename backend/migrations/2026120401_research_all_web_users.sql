-- Semua pengguna website yang login otomatis menjadi peserta penelitian.
-- Dasar persetujuan: pemberitahuan penelitian di halaman login website.
-- Kode peserta (P-001, P-002, ...) dibuat otomatis saat pertanyaan pertama terekam.
-- Mahasiswa yang menarik diri ditandai withdrawn_at dan tidak direkam lagi.
BEGIN;

ALTER TABLE public.research_participants ADD COLUMN IF NOT EXISTS withdrawn_at timestamptz;
COMMENT ON COLUMN public.research_participants.consented_at IS
    'Waktu pertanyaan pertama terekam (persetujuan tersirat lewat pemberitahuan di halaman login).';
COMMENT ON COLUMN public.research_participants.withdrawn_at IS
    'Diisi saat mahasiswa menarik diri; rekamannya dihapus dan perekaman berhenti.';

CREATE SEQUENCE IF NOT EXISTS public.research_participant_code_seq;
SELECT setval(
    'public.research_participant_code_seq',
    coalesce((SELECT max(substring(code FROM 3)::integer) FROM public.research_participants), 0) + 1,
    false
);

REVOKE ALL ON SEQUENCE public.research_participant_code_seq FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SEQUENCE public.research_participant_code_seq TO service_role;
GRANT UPDATE ON public.research_participants TO service_role;
GRANT DELETE ON public.research_turns TO service_role;

CREATE OR REPLACE FUNCTION public.record_research_turn(
    p_account uuid, p_request uuid, p_started_at timestamptz, p_session text,
    p_question text, p_answer text, p_sources jsonb, p_status text,
    p_http_status integer, p_error_source text, p_total_ms numeric
)
RETURNS void
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_participant public.research_participants%ROWTYPE;
BEGIN
    SELECT * INTO v_participant FROM public.research_participants WHERE mahasiswa_id = p_account;
    IF NOT FOUND THEN
        INSERT INTO public.research_participants (mahasiswa_id, code, consented_at)
        VALUES (
            p_account,
            'P-' || lpad(nextval('public.research_participant_code_seq')::text, 3, '0'),
            p_started_at
        )
        ON CONFLICT (mahasiswa_id) DO NOTHING;
        SELECT * INTO v_participant FROM public.research_participants WHERE mahasiswa_id = p_account;
    END IF;

    IF v_participant.withdrawn_at IS NOT NULL THEN
        RETURN;
    END IF;

    INSERT INTO public.research_turns (
        request_id, participant_id, occurred_at, session_code, question, answer,
        sources, status, http_status, error_source, total_ms
    )
    VALUES (
        p_request, v_participant.id, p_started_at, md5(v_participant.id::text || ':' || p_session),
        p_question, p_answer, p_sources, p_status, p_http_status, p_error_source, p_total_ms
    )
    ON CONFLICT (request_id) DO NOTHING;
END;
$$;

CREATE OR REPLACE FUNCTION public.withdraw_research_participant(p_account uuid)
RETURNS text
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_code text;
BEGIN
    INSERT INTO public.research_participants (mahasiswa_id, code, consented_at, withdrawn_at)
    VALUES (
        p_account,
        'P-' || lpad(nextval('public.research_participant_code_seq')::text, 3, '0'),
        now(), now()
    )
    ON CONFLICT (mahasiswa_id) DO UPDATE SET withdrawn_at = now()
    RETURNING code INTO v_code;

    DELETE FROM public.research_turns AS t
    USING public.research_participants AS p
    WHERE t.participant_id = p.id AND p.mahasiswa_id = p_account;

    RETURN v_code;
END;
$$;

REVOKE ALL ON FUNCTION public.withdraw_research_participant(uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.withdraw_research_participant(uuid) TO service_role;

INSERT INTO public.app_schema_migrations (version, description)
VALUES ('2026120401', 'Record research turns for all website users')
ON CONFLICT (version) DO NOTHING;

COMMIT;
