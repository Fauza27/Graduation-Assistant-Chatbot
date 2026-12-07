-- Keep the last published version searchable while a content edit is staged,
-- processing, or failed. Apply after the chunk and retrieval consistency scripts.
BEGIN;

ALTER TABLE public.child_documents
    ADD COLUMN IF NOT EXISTS searchable_published_title text,
    ADD COLUMN IF NOT EXISTS searchable_published_pages text[];

-- Older unfinished edits do not have a historical title/pages snapshot.
-- Start preserving them on publication or from their next synchronized state.
UPDATE public.child_documents
SET searchable_published_title = title,
    searchable_published_pages = pages
WHERE embedding_status = 'success'
  AND searchable_published_title IS NULL;

CREATE OR REPLACE FUNCTION public.capture_searchable_chunk_metadata()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    IF NEW.embedding_status = 'success' THEN
        NEW.searchable_published_title := NEW.title;
        NEW.searchable_published_pages := NEW.pages;
    ELSIF TG_OP = 'UPDATE' AND OLD.embedding_status = 'success'
        AND NEW.published_content = OLD.content THEN
        NEW.searchable_published_title := OLD.title;
        NEW.searchable_published_pages := OLD.pages;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS capture_searchable_chunk_metadata ON public.child_documents;
CREATE TRIGGER capture_searchable_chunk_metadata
BEFORE INSERT OR UPDATE OF embedding_status, content, title, pages, published_content
ON public.child_documents
FOR EACH ROW EXECUTE FUNCTION public.capture_searchable_chunk_metadata();

-- Keep the two branches separate so the existing text index is usable for
-- synchronized rows, without ranking unapproved draft content.
CREATE INDEX IF NOT EXISTS child_documents_pending_published_fts_idx
ON public.child_documents USING gin (to_tsvector('indonesian', published_content))
WHERE embedding_status IN ('stale', 'processing', 'failed')
  AND published_content IS NOT NULL
  AND searchable_published_title IS NOT NULL;

CREATE OR REPLACE VIEW public.searchable_knowledge_chunks
WITH (security_invoker = true) AS
SELECT id, parent_id, title, content, section, pages, source, metadata, embedding
FROM public.child_documents
WHERE embedding_status = 'success'
UNION ALL
SELECT id, parent_id, searchable_published_title, published_content,
       section, searchable_published_pages, source, metadata, embedding
FROM public.child_documents
WHERE embedding_status IN ('stale', 'processing', 'failed')
  AND published_content IS NOT NULL
  AND searchable_published_title IS NOT NULL;

REVOKE ALL ON public.searchable_knowledge_chunks FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.searchable_knowledge_chunks TO service_role;

CREATE OR REPLACE FUNCTION public.hybrid_search(
    query_text text,
    query_embedding public.vector,
    match_count integer DEFAULT 10,
    fts_weight double precision DEFAULT 0.3,
    vector_weight double precision DEFAULT 0.7,
    rrf_k integer DEFAULT 60,
    filter_section text DEFAULT NULL,
    filter_source text DEFAULT NULL
)
RETURNS TABLE (
    id text, parent_id text, title text, content text, section text,
    pages text[], source text, metadata jsonb, fts_rank double precision,
    vector_rank double precision, rrf_score double precision
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    WITH fts_results AS (
        SELECT
            cd.id,
            ROW_NUMBER() OVER (
                ORDER BY ts_rank(
                    to_tsvector('indonesian', cd.content),
                    websearch_to_tsquery('indonesian', query_text)
                ) DESC
            ) AS rank_ix
        FROM public.searchable_knowledge_chunks cd
        WHERE TRUE
            AND to_tsvector('indonesian', cd.content) @@ websearch_to_tsquery('indonesian', query_text)
            AND (filter_section IS NULL OR cd.section ILIKE filter_section || '%')
            AND (filter_source IS NULL OR cd.source = filter_source)
        ORDER BY rank_ix
        LIMIT match_count * 2
    ),
    vector_results AS (
        SELECT
            cd.id,
            ROW_NUMBER() OVER (
                ORDER BY cd.embedding <=> query_embedding
            ) AS rank_ix
        FROM public.searchable_knowledge_chunks cd
        WHERE TRUE
            AND cd.embedding IS NOT NULL
            AND (filter_section IS NULL OR cd.section ILIKE filter_section || '%')
            AND (filter_source IS NULL OR cd.source = filter_source)
        ORDER BY rank_ix
        LIMIT match_count * 2
    ),
    rrf_scores AS (
        SELECT
            COALESCE(fts.id, vec.id) AS id,
            COALESCE(1.0 / (rrf_k + fts.rank_ix), 0.0) AS fts_score,
            COALESCE(1.0 / (rrf_k + vec.rank_ix), 0.0) AS vector_score,
            (
                fts_weight * COALESCE(1.0 / (rrf_k + fts.rank_ix), 0.0)
                + vector_weight * COALESCE(1.0 / (rrf_k + vec.rank_ix), 0.0)
            ) AS combined
        FROM fts_results fts
        FULL OUTER JOIN vector_results vec ON fts.id = vec.id
    )
    SELECT
        cd.id,
        cd.parent_id,
        cd.title,
        cd.content,
        cd.section,
        cd.pages,
        cd.source,
        cd.metadata,
        rrf.fts_score::FLOAT AS fts_rank,
        rrf.vector_score::FLOAT AS vector_rank,
        rrf.combined::FLOAT AS rrf_score
    FROM rrf_scores rrf
    JOIN public.searchable_knowledge_chunks cd ON cd.id = rrf.id
    ORDER BY rrf.combined DESC
    LIMIT match_count;
END;
$$;

CREATE OR REPLACE FUNCTION public.match_child_documents(
    query_embedding public.vector,
    match_threshold double precision DEFAULT 0.0,
    match_count integer DEFAULT 10,
    filter_section text DEFAULT NULL,
    filter_source text DEFAULT NULL
)
RETURNS TABLE (
    id text, parent_id text, title text, content text, section text,
    pages text[], source text, metadata jsonb, similarity double precision
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        cd.id,
        cd.parent_id,
        cd.title,
        cd.content,
        cd.section,
        cd.pages,
        cd.source,
        cd.metadata,
        1 - (cd.embedding <=> query_embedding) AS similarity
    FROM public.searchable_knowledge_chunks cd
    WHERE TRUE
        AND cd.embedding IS NOT NULL
        AND (1 - (cd.embedding <=> query_embedding)) > match_threshold
        AND (filter_section IS NULL OR cd.section ILIKE filter_section || '%')
        AND (filter_source IS NULL OR cd.source = filter_source)
    ORDER BY cd.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

CREATE OR REPLACE FUNCTION public.match_documents(
    query_embedding public.vector,
    match_count integer DEFAULT 10
)
RETURNS TABLE (
    id text, content text, metadata jsonb, similarity double precision
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        cd.id,
        cd.content,
        cd.metadata,
        1 - (cd.embedding <=> query_embedding) AS similarity
    FROM public.searchable_knowledge_chunks cd
    WHERE TRUE
        AND cd.embedding IS NOT NULL
    ORDER BY cd.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

CREATE OR REPLACE FUNCTION public.search_fts_child_documents(
    query_text text,
    match_count integer DEFAULT 10,
    filter_section text DEFAULT NULL,
    filter_source text DEFAULT NULL
)
RETURNS TABLE (
    id text, parent_id text, title text, content text, section text,
    pages text[], source text, metadata jsonb, fts_rank double precision
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        cd.id,
        cd.parent_id,
        cd.title,
        cd.content,
        cd.section,
        cd.pages,
        cd.source,
        cd.metadata,
        ts_rank(
            to_tsvector('indonesian', cd.content),
            websearch_to_tsquery('indonesian', query_text)
        )::FLOAT AS fts_rank
    FROM public.searchable_knowledge_chunks cd
    WHERE TRUE
        AND to_tsvector('indonesian', cd.content) @@ websearch_to_tsquery('indonesian', query_text)
        AND (filter_section IS NULL OR cd.section ILIKE filter_section || '%')
        AND (filter_source IS NULL OR cd.source = filter_source)
    ORDER BY fts_rank DESC
    LIMIT match_count;
END;
$$;

INSERT INTO public.app_schema_migrations (version, description)
VALUES ('2026111601', 'Keep published knowledge chunks searchable during edits')
ON CONFLICT (version) DO NOTHING;

NOTIFY pgrst, 'reload schema';
COMMIT;

