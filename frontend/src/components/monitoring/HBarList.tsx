'use client';
// Komponen: daftar batang horizontal untuk perbandingan nilai.

export interface HBarItem {
  label: string;
  value: number;
  valueLabel?: string;
}

/** Daftar batang mendatar; panjang batang sebanding dengan nilai terbesar. */
export default function HBarList({ items, numbered }: { items: HBarItem[]; numbered?: boolean }) {
  const maxVal = Math.max(...items.map((item) => item.value), 0) || 1;

  return (
    <div className="hbar-list">
      {items.map((item, index) => (
        <div key={index} className="hbar-row">
          <div className="hbar-row-top">
            <span className="hb-label">
              {numbered && <span className="hb-step-num">{index + 1}</span>}
              {item.label}
            </span>
            <span className="hb-value">{item.valueLabel ?? item.value}</span>
          </div>
          <div className="hbar-track">
            <div className="hbar-fill" style={{ width: `${Math.max(2, (item.value / maxVal) * 100)}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}
