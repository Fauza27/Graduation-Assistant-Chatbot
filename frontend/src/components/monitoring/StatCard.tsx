'use client';
// Komponen: kartu satu metrik pada halaman monitoring.

import type { LucideIcon } from 'lucide-react';

export type StatColor = 'purple' | 'amber' | 'coral' | 'teal';

interface StatCardProps {
  label: string;
  value: string;
  icon: LucideIcon;
  color?: StatColor;
  note?: string;
  /** Penjelasan singkat arti angka pada kartu. */
  hint?: string;
  /** Beri bingkai peringatan, mis. saat jumlah kegagalan lebih dari nol. */
  warn?: boolean;
}

export default function StatCard({ label, value, icon: Icon, color = 'purple', note, hint, warn }: StatCardProps) {
  return (
    <div className={`astat-card astat-${color}${warn ? ' astat-sev-warn' : ''}`}>
      <div className="astat-icon">
        <Icon style={{ width: 18, height: 18 }} />
      </div>
      <div className="astat-body">
        <span className="astat-label">{label}</span>
        <span className="astat-value">{value}</span>
        {note && <span className="astat-note">{note}</span>}
        {hint && <span className="astat-hint">{hint}</span>}
      </div>
    </div>
  );
}
