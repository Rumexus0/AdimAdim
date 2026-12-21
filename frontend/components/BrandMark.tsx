export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true" className="shrink-0">
      <rect x="2" y="2" width="20" height="20" rx="6" fill="var(--primary-bg)" />
      <path
        d="M7 16.5L10.5 13L13.5 13L17 7.5"
        stroke="var(--primary-fg)"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="17" cy="7.5" r="1.4" fill="var(--primary-fg)" />
    </svg>
  );
}
