import { cn } from "../lib/cn";
import { detailsOffre, libelleOffre, urlOffreValide } from "../lib/offres";
import type { OffreSource } from "../lib/types";
import { Icon } from "./icons";

const CLASSES_BADGE =
  "offre-badge inline-flex items-center gap-0.5 whitespace-nowrap rounded-md border border-border bg-muted/60 px-1.5 py-px align-baseline font-mono text-[0.78em] font-medium leading-4 text-foreground";

export function OffreBadge({
  code,
  offre,
  className,
}: {
  code: string;
  offre?: OffreSource | null;
  className?: string;
}) {
  if (offre && urlOffreValide(offre.url)) {
    return (
      <a
        href={offre.url}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={libelleOffre(code, offre)}
        title={detailsOffre(offre) || libelleOffre(code, offre)}
        className={cn(
          CLASSES_BADGE,
          "transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          className,
        )}
      >
        <span>{code}</span>
        <Icon nom="externe" className="h-3 w-3 opacity-70" />
      </a>
    );
  }
  return (
    <span
      className={cn(CLASSES_BADGE, className)}
      title={offre ? detailsOffre(offre) || undefined : undefined}
    >
      {code}
    </span>
  );
}
