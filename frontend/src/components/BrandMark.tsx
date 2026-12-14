/** Lambang lingkaran STMIK Widya Cipta Dharma. */
export default function BrandMark({ className = '' }: { className?: string }) {
  return (
    <svg className={`brand-mark ${className}`} viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg">
      <circle cx="20" cy="20" r="19" fill="#F5F1FC" stroke="#6D28D9" strokeWidth="1.4" />
      <circle cx="20" cy="20" r="12.5" fill="none" stroke="#6D28D9" strokeWidth="1.4" />
      <circle cx="20" cy="20" r="4" fill="#6D28D9" />
    </svg>
  );
}
