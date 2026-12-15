// Komponen: label dan nilai untuk menampilkan satu informasi.
import type { ReactNode } from 'react';

/** Satu pasang label dan nilai. */
export default function InfoField({ label, children, mono }: {
  label: ReactNode;
  children: ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="info-field">
      <span className="info-label">{label}</span>
      <span className={`info-value ${mono ? 'atable-mono' : ''}`}>{children}</span>
    </div>
  );
}
