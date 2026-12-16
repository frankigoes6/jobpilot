export function Logo({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <path d="M12 2.5 12 17 3 21 12 2.5Z" fill="currentColor" />
      <path d="M12 2.5 21 21 12 17V2.5Z" fill="currentColor" fillOpacity="0.7" />
    </svg>
  );
}
