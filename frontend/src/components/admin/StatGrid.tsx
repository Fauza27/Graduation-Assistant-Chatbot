// Komponen: ringkasan statistik pengetahuan dalam bentuk kisi.
import { Box, Clock, FileText, Layers } from 'lucide-react';
import type { SummaryStats } from '@/lib/adminTypes';
import { fmtDateTime } from '@/lib/monitoringUtils';

export default function StatGrid({ summary }: { summary: SummaryStats }) {
  const { last_updated_at: updatedAt } = summary;
  const stats = [
    { icon: FileText, label: 'Total Dokumen', value: summary.total_documents, unit: 'dokumen' },
    { icon: Layers, label: 'Total Parent Chunk', value: summary.total_parents, unit: 'parent' },
    { icon: Box, label: 'Total Child Chunk', value: summary.total_children, unit: 'child chunk' },
    {
      icon: Clock,
      label: 'Terakhir Diupdate',
      value: updatedAt ? fmtDateTime(updatedAt) : 'Belum pernah',
      unit: updatedAt ? 'WITA' : '',
      isDate: true,
    },
  ];

  return (
    <div className="stat-grid">
      {stats.map(({ icon: Icon, label, value, unit, isDate }) => (
        <div key={label} className="card stat-card">
          <div className="stat-icon"><Icon /></div>
          <div className="stat-meta">
            <div className="stat-label">{label}</div>
            <div className={`stat-value ${isDate ? 'stat-value-date' : ''}`}>{value}</div>
            <div className="stat-sub">{unit}</div>
          </div>
        </div>
      ))}
    </div>
  );
}
