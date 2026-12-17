import type { Etape } from "../lib/types";
import { Icon } from "./icons";

function IconeStatut({ statut }: { statut: "debut" | "ok" | "refus" | "erreur" }) {
  if (statut === "debut") {
    return <Icon nom="spinner" className="spinner h-3.5 w-3.5 text-muted-foreground" />;
  }
  if (statut === "ok") {
    return <Icon nom="check" className="h-3.5 w-3.5 text-vert dark:text-emerald-400" />;
  }
  if (statut === "refus") {
    return <Icon nom="ban" className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />;
  }
  return <Icon nom="alert" className="h-3.5 w-3.5 text-destructive" />;
}

export function ToolTimeline({ etapes, running = false }: { etapes: Etape[]; running?: boolean }) {
  if (etapes.length === 0) return null;
  return (
    <ol
      className="mb-2 max-w-full space-y-1 rounded-[6px] border-y-2 border-r-2 border-l-4 border-l-bleu border-line bg-background px-3 py-2 font-mono text-[11px] text-muted-foreground animate-fade-in"
      aria-label="Activité de l'assistant"
    >
      {etapes.map((etape, i) => {
        if (etape.type === "statut") {
          const enCours = running && i === etapes.length - 1;
          return (
            <li key={`s-${i}`} className="flex items-start gap-2">
              {enCours ? (
                <Icon nom="spinner" className="spinner mt-0.5 h-3.5 w-3.5 shrink-0" />
              ) : (
                <span
                  className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-muted-foreground/50"
                  aria-hidden="true"
                />
              )}
              <span className="leading-5">{etape.texte}</span>
            </li>
          );
        }
        const args = etape.arguments ? JSON.stringify(etape.arguments) : "";
        return (
          <li
            key={`o-${i}-${etape.nom}`}
            className="flex items-start gap-2"
            title={args || undefined}
          >
            <span className="mt-0.5 shrink-0">
              <IconeStatut statut={etape.statut} />
            </span>
            <span className="min-w-0 break-words leading-5">
              <span className="font-bold text-foreground/90">{etape.nom}</span>
              {etape.resume ? <span> : {etape.resume}</span> : null}
              {etape.statut === "refus" ? <span className="sr-only"> (refusé)</span> : null}
              {etape.statut === "erreur" ? <span className="sr-only"> (erreur)</span> : null}
              {etape.statut === "debut" ? <span className="sr-only"> (en cours)</span> : null}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export function ErreurEncadre({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="mt-2 flex items-start gap-2 rounded-[5px] border-2 border-rouge bg-rouge/10 px-3 py-2 font-mono text-[11px] text-rouge dark:text-red-300"
    >
      <Icon nom="alert" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <span className="whitespace-pre-wrap leading-5">{message}</span>
    </div>
  );
}
