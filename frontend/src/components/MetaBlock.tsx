import {
  filtrerArtefacts,
  filtrerFichiers,
  filtrerOffres,
  filtrerOutils,
  filtrerSources,
  formatFooter,
  tronquer,
} from "../lib/format";
import type { MetaStockee } from "../lib/types";
import { Icon } from "./icons";
import { OffreBadge } from "./OffreBadge";
import { Badge } from "./ui/badge";

export function MetaBlock({ meta }: { meta: MetaStockee }) {
  const sources = filtrerSources(meta);
  const offres = filtrerOffres(meta);
  const totalSources = sources.length + offres.length;
  const outils = filtrerOutils(meta);
  const fichiers = filtrerFichiers(meta);
  const artefacts = filtrerArtefacts(meta);
  const footer = formatFooter(meta);

  return (
    <div className="mt-3 space-y-2 text-xs text-muted-foreground">
      {meta.erreur ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-destructive"
        >
          <Icon nom="alert" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span className="whitespace-pre-wrap leading-5">{meta.erreur}</span>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-1.5">
        {meta.abstention ? <Badge variant="outline">Abstention</Badge> : null}
        {meta.confirmation_demandee ? (
          <Badge variant="outline">Confirmation demandée</Badge>
        ) : null}
      </div>

      {totalSources > 0 ? (
        <details className="group rounded-lg border border-border/70 bg-muted/30 px-3 py-2">
          <summary className="flex cursor-pointer list-none items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground">
            <Icon nom="chevron" className="h-3.5 w-3.5 transition-transform group-open:rotate-180" />
            Sources ({totalSources})
          </summary>
          {sources.length > 0 ? (
            <ul className="mt-2 space-y-1.5">
              {sources.map((source, i) => (
                <li key={`${source.id}-${i}`} className="flex items-start gap-2">
                  <Badge variant="outline" className="shrink-0 font-mono">
                    {source.id}
                  </Badge>
                  <span className="min-w-0 leading-5" title={source.extrait}>
                    {tronquer(source.extrait, 220)}
                  </span>
                </li>
              ))}
            </ul>
          ) : null}
          {offres.length > 0 ? (
            <div className={sources.length > 0 ? "mt-3 space-y-1.5" : "mt-2 space-y-1.5"}>
              <p className="text-[11px] font-medium text-muted-foreground">
                Offres citées ({offres.length})
              </p>
              <ul className="space-y-1.5">
                {offres.map((offre, i) => (
                  <li
                    key={`${offre.code}-${i}`}
                    className="flex flex-wrap items-center gap-x-2 gap-y-1"
                  >
                    <OffreBadge code={offre.code} offre={offre} className="shrink-0" />
                    <span className="min-w-0 leading-5 text-foreground/90" title={offre.description || undefined}>
                      {offre.titre || offre.code}
                    </span>
                    {offre.entreprise || offre.source_label ? (
                      <span className="min-w-0 leading-5">
                        {[offre.entreprise, offre.source_label].filter(Boolean).join(" · ")}
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </details>
      ) : (
        <p className="text-[11px] text-muted-foreground/70">Aucune source</p>
      )}

      {outils.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px]">Outils utilisés :</span>
          {outils.map((outil, i) => (
            <Badge key={`${outil}-${i}`} variant="outline" className="font-mono">
              {outil}
            </Badge>
          ))}
        </div>
      ) : null}

      {fichiers.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          {fichiers.map((fichier, i) => (
            <a
              key={`${fichier.url}-${i}`}
              href={fichier.url}
              download={fichier.nom || undefined}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-foreground transition-colors hover:bg-accent"
            >
              <Icon nom="download" className="h-3.5 w-3.5" />
              {fichier.nom || fichier.chemin || "Télécharger"}
            </a>
          ))}
        </div>
      ) : artefacts.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px]">Artefacts :</span>
          {artefacts.map((artefact, i) => (
            <Badge key={`${artefact}-${i}`} variant="outline">
              {artefact}
            </Badge>
          ))}
        </div>
      ) : null}

      {footer ? <p className="text-[11px] text-muted-foreground/80">{footer}</p> : null}
    </div>
  );
}
