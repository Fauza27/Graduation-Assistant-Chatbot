// Komponen: tampilan saat data kosong.
import type { LucideIcon } from 'lucide-react';

export default function EmptyState({ icon: Icon, title, children }: {
  icon: LucideIcon;
  title: string;
  children: string;
}) {
  return (
    <div className="empty-state">
      <div className="empty-icon"><Icon /></div>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}
