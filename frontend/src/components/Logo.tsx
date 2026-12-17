export function Logo({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <path d="M22 2 2 10.5l7.2 2.6L22 2Z" fill="currentColor" />
      <path d="M22 2 9.2 13.1 11.5 21 22 2Z" fill="currentColor" fillOpacity="0.65" />
    </svg>
  );
}
