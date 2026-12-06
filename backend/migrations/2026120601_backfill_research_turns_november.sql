-- Salin pertanyaan website November (sebelum perekaman otomatis aktif) ke tabel penelaahan.
-- Sumber: request_metrics (pertanyaan, status) dan conversation_sessions.turns (jawaban, sumber).
-- Hanya menambah baris ke research_participants dan research_turns; data asal tidak diubah.
-- Kode peserta P-001, P-002, ... berurutan menurut pertanyaan pertama.
begin;
create temp table bf_m on commit drop as
select m.* from request_metrics m
join mahasiswa_accounts a on a.mahasiswa_id::text = m.mahasiswa_id
where m.channel = 'website' and m.question is not null and m.session_id is not null
  and coalesce(m.http_status, 0) not in (400, 401, 403, 422)
  and m.created_at >= '2026-11-01' and m.created_at < '2026-12-04';

insert into research_participants (mahasiswa_id, code, consented_at)
select f.mid, 'P-' || lpad(row_number() over (order by f.first_at)::text, 3, '0'), f.first_at
from (select mahasiswa_id::uuid mid, min(created_at) first_at from bf_m group by 1) f
where not exists (select 1 from research_participants p where p.mahasiswa_id = f.mid)
  and (select count(*) from research_participants) = 0;

insert into research_turns (request_id, participant_id, occurred_at, session_code, question, answer,
                            sources, status, http_status, error_source, total_ms)
select m.request_id, p.id, m.created_at, md5(p.id::text || ':' || m.session_id), m.question,
       case when m.status = 'success' then a.elem->>'content' end,
       case when m.status = 'success' then coalesce(a.elem->'sources', '[]'::jsonb) else '[]'::jsonb end,
       m.status, m.http_status, m.error_source, m.total_ms
from bf_m m
join research_participants p on p.mahasiswa_id = m.mahasiswa_id::uuid
left join lateral (
    select t2.elem
    from conversation_sessions s
    cross join lateral jsonb_array_elements(s.turns) with ordinality t(elem, i)
    join lateral jsonb_array_elements(s.turns) with ordinality t2(elem, i2) on t2.i2 = t.i + 1
    where s.session_id = m.session_id and t.elem->>'role' = 'user'
      and t.elem->>'content' = m.question and t2.elem->>'role' = 'assistant'
    order by abs((t.elem->>'timestamp')::float - extract(epoch from m.created_at))
    limit 1
) a on true
on conflict (request_id) do nothing;

select setval('public.research_participant_code_seq',
              coalesce((select max(substring(code from 3)::integer) from research_participants), 0) + 1, false);
commit;

select (select count(*) from research_participants) peserta,
       (select count(*) from research_turns) rekaman,
       (select count(*) from research_turns where answer is not null) berjawab;
