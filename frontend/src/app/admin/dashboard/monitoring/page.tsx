'use client';

import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import {
  CircleHelp, Clock, FileSearch, Hourglass, MessagesSquare, ServerCrash, Timer, TriangleAlert,
} from 'lucide-react';
import { getDomains, getProblems, getSummary, getTopSections } from '@/lib/monitoringApi';
import type {
  DomainCount, FailureKind, Period, ProblemPage, Section, Summary, TopSections,
} from '@/lib/monitoringTypes';
import {
  fmtDateTime, fmtSeconds, fmtThousand, formatChannel, formatDomain, KIND_LABELS, MONITORING_START, parseRequestId, witaDay,
} from '@/lib/monitoringUtils';
import HBarList from '@/components/monitoring/HBarList';
import QueryDetailModal from '@/components/monitoring/QueryDetailModal';
import StatCard from '@/components/monitoring/StatCard';
import '../../monitoring.css';

interface Report {
  summary: Summary;
  problems: ProblemPage;
  sections: TopSections;
  domains: DomainCount[];
}

const FAILURE_CARDS = [
  { kind: 'quota', icon: Hourglass },
  { kind: 'model', icon: ServerCrash },
  { kind: 'retrieval', icon: FileSearch },
  { kind: 'timeout', icon: Timer },
  { kind: 'other', icon: TriangleAlert },
] as const satisfies readonly { kind: FailureKind; icon: unknown }[];

export default function MonitoringPage() {
  const [filter, setFilter] = useState<Period>(() => ({
    start: witaDay(6) < MONITORING_START ? MONITORING_START : witaDay(6),
    end: witaDay(),
  }));
  const [period, setPeriod] = useState(filter);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState('');
  const [detailId, setDetailId] = useState<string | null>(null);

  // Setiap kali periode diterapkan, muat keempat ringkasan sekaligus.
  useEffect(() => {
    let active = true;
    Promise.all([getSummary(period), getProblems(period, 0), getTopSections(period), getDomains(period)])
      .then(([summary, problems, sections, domains]) => {
        if (active) setReport({ summary: summary.data, problems, sections: sections.data, domains: domains.data });
      })
      .catch((reason) => { if (active) setError(messageOf(reason)); });
    return () => { active = false; };
  }, [period]);

  function applyFilter(event: FormEvent) {
    event.preventDefault();
    setReport(null);
    setError('');
    setPeriod({ ...filter }); // objek baru, jadi tombol ini juga berfungsi sebagai muat ulang
  }

  async function loadMoreProblems() {
    if (!report || report.problems.next_offset === null) return;
    try {
      const page = await getProblems(period, report.problems.next_offset);
      setReport({
        ...report,
        problems: { data: [...report.problems.data, ...page.data], next_offset: page.next_offset },
      });
    } catch (reason) {
      setError(messageOf(reason));
    }
  }

  return (
    <div>
      <div className="mon-page-header">
        <div>
          <h1>Monitoring</h1>
          <p>
            Pertanyaan yang masuk, yang gagal atau tidak terjawab, dan bagian panduan yang dipakai menjawab.
            Pertanyaan pengujian tidak dihitung.
          </p>
        </div>
        <form className="mon-toolbar" onSubmit={applyFilter}>
          <label>Mulai (WITA)
            <input type="date" required value={filter.start} min={MONITORING_START} max={filter.end}
              onChange={(event) => setFilter({ ...filter, start: event.target.value })} />
          </label>
          <label>Selesai (WITA)
            <input type="date" required value={filter.end} min={filter.start}
              onChange={(event) => setFilter({ ...filter, end: event.target.value })} />
          </label>
          <button className="btn btn-primary" disabled={!report && !error}>Tampilkan</button>
        </form>
      </div>

      {error && <p className="modal-error" role="alert">{error}</p>}
      {!report && !error && <p className="modal-loading" role="status">Memuat data…</p>}
      {report && (
        <>
          <SummaryCards summary={report.summary} />
          <ProblemTable page={report.problems} onOpen={setDetailId} onMore={loadMoreProblems} />
          <RequestLookup onOpen={setDetailId} />
          <div className="apanel-row">
            <TopSectionsPanel sections={report.sections} />
            <DomainsPanel domains={report.domains} total={report.summary.total} />
          </div>
        </>
      )}

      <QueryDetailModal key={detailId} requestId={detailId} onClose={() => setDetailId(null)} />
    </div>
  );
}

function SummaryCards({ summary }: { summary: Summary }) {
  const share = (count: number) =>
    summary.total ? `${((count / summary.total) * 100).toLocaleString('id-ID', { maximumFractionDigits: 1 })}% dari total` : undefined;

  return (
    <div className="astat-grid">
      <StatCard label="Total pertanyaan" value={fmtThousand(summary.total)} icon={MessagesSquare} />
      {FAILURE_CARDS.map(({ kind, icon }) => (
        <StatCard key={kind} label={`Gagal: ${KIND_LABELS[kind].toLowerCase()}`} icon={icon} color="coral"
          value={fmtThousand(summary.failed[kind])} note={share(summary.failed[kind])}
          warn={summary.failed[kind] > 0} />
      ))}
      <StatCard label="Tidak terjawab" value={fmtThousand(summary.unanswered)} icon={CircleHelp} color="amber"
        note={share(summary.unanswered)} />
      <StatCard label="Median waktu jawab" value={fmtSeconds(summary.median_ms)} icon={Clock} color="teal"
        note="dari pertanyaan yang berhasil diproses" />
    </div>
  );
}

function ProblemTable({ page, onOpen, onMore }: {
  page: ProblemPage;
  onOpen: (requestId: string) => void;
  onMore: () => void;
}) {
  return (
    <section className="apanel mon-section">
      <h3>Pertanyaan gagal dan tidak terjawab</h3>
      <p className="apanel-desc">
        Terbaru di atas. Pilih teks pertanyaan untuk melihat rinciannya.
      </p>
      {page.data.length === 0 ? <p className="atable-empty">Tidak ada pertanyaan bermasalah pada periode ini.</p> : (
        <div className="atable-scroll">
          <table className="atable">
            <thead><tr><th>Waktu (WITA)</th><th>Kanal</th><th>Jenis</th><th>Pertanyaan</th></tr></thead>
            <tbody>
              {page.data.map((problem) => (
                <tr key={problem.request_id}>
                  <td className="atable-mono">{fmtDateTime(problem.created_at)}</td>
                  <td>{formatChannel(problem.channel)}</td>
                  <td>
                    <span className={`status-badge ${problem.kind === 'unanswered' ? 'status-warning' : 'status-danger'}`}>
                      {KIND_LABELS[problem.kind]}
                    </span>
                  </td>
                  <td>
                    <button type="button" className="mon-question-btn" onClick={() => onOpen(problem.request_id)}>
                      {problem.question || '(tanpa teks pertanyaan)'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {page.next_offset !== null && (
        <button type="button" className="atable-more-link" onClick={onMore}>Muat pertanyaan berikutnya</button>
      )}
    </section>
  );
}

/** Membuka rincian satu permintaan dari ID-nya, termasuk permintaan yang berhasil. */
function RequestLookup({ onOpen }: { onOpen: (requestId: string) => void }) {
  const [input, setInput] = useState('');
  const [invalid, setInvalid] = useState(false);

  function open(event: FormEvent) {
    event.preventDefault();
    const requestId = parseRequestId(input);
    setInvalid(!requestId);
    if (requestId) onOpen(requestId);
  }

  return (
    <section className="apanel mon-section">
      <h3>Telusuri satu permintaan</h3>
      <p className="apanel-desc">
        Masukkan ID permintaan untuk melihat status dan lama pemrosesannya, termasuk permintaan yang berhasil.
      </p>
      <form className="mon-toolbar" onSubmit={open}>
        <label>ID permintaan
          <input className="mon-id-input" value={input} placeholder="contoh: 3b661416-ad01-4b88-940e-bc100bb3ae5f"
            aria-invalid={invalid} onChange={(event) => setInput(event.target.value)} />
        </label>
        <button className="btn btn-outline">Buka rincian</button>
      </form>
      {invalid && (
        <p className="mon-input-error" role="alert">
          ID permintaan tidak valid. Salin ID lengkapnya (36 karakter), misalnya dari jendela rincian atau log layanan.
        </p>
      )}
    </section>
  );
}

function TopSectionsPanel({ sections }: { sections: TopSections }) {
  return (
    <section className="apanel">
      <h3>Bagian panduan paling sering dirujuk</h3>
      <p className="apanel-desc">Jumlah pertanyaan yang jawabannya memakai bagian tersebut.</p>
      {sections.top.length === 0 ? <p className="atable-empty">Belum ada bagian yang dirujuk pada periode ini.</p> : (
        <HBarList numbered items={sections.top.map((section) => ({
          label: sectionName(section), value: section.count, valueLabel: `${fmtThousand(section.count)} pertanyaan`,
        }))} />
      )}
      {sections.never_retrieved.length > 0 && (
        <details className="mon-details">
          <summary>
            {sections.never_retrieved.length} dari {sections.total_sections} bagian belum pernah dirujuk pada periode ini
          </summary>
          <ul>
            {sections.never_retrieved.map((section) => <li key={section.parent_id}>{sectionName(section)}</li>)}
          </ul>
        </details>
      )}
    </section>
  );
}

function DomainsPanel({ domains, total }: { domains: DomainCount[]; total: number }) {
  return (
    <section className="apanel">
      <h3>Sebaran pertanyaan per panduan</h3>
      <p className="apanel-desc">Panduan yang dikenali dari isi pertanyaan, dari {fmtThousand(total)} pertanyaan.</p>
      {domains.length === 0 ? <p className="atable-empty">Belum ada pertanyaan pada periode ini.</p> : (
        <HBarList items={domains.map((row) => ({
          label: formatDomain(row.domain), value: row.count, valueLabel: fmtThousand(row.count),
        }))} />
      )}
    </section>
  );
}

function sectionName(section: Section): string {
  if (!section.title) return `${section.parent_id} (bagian sudah dihapus)`;
  return `${formatDomain(section.domain)} · ${section.title}`;
}

function messageOf(reason: unknown): string {
  return reason instanceof Error ? reason.message : 'Gagal memuat data.';
}
