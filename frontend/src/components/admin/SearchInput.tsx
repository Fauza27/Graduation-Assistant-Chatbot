// Komponen: kotak pencarian dengan ikon.
import { Search } from 'lucide-react';

export default function SearchInput({ value, onChange, placeholder }: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <div className="input-search">
      <Search className="icon-sm" />
      <input
        className="input"
        placeholder={placeholder}
        autoComplete="off"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}
