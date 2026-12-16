import type { Meta, OffreSource, SourceItem, FichierArtefact } from "./types";

function nombreFr(valeur: number): string {
  const entier = Math.round(Number.isFinite(valeur) ? valeur : 0);
  return String(entier).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

export function formatCoutUsd(cout: number): string {
  const v = Number.isFinite(cout) && cout > 0 ? cout : 0;
  const decimales = v >= 1 ? 2 : 4;
  const texte = v.toFixed(decimales).replace(".", ",");
  return `${texte} $`;
}

export function formatDuree(secondes: number): string {
  const v = Number.isFinite(secondes) && secondes > 0 ? secondes : 0;
  return `${v.toFixed(1).replace(".", ",")} s`;
}

/** Footer discret : "1 234 tokens in · 567 out · 0,0021 $ · 3,4 s · modèle · N2" */
export function formatFooter(meta: Meta): string {
  const morceaux = [
    `${nombreFr(meta.tokens_in)} tokens in`,
    `${nombreFr(meta.tokens_out)} out`,
    formatCoutUsd(meta.cout_usd),
    formatDuree(meta.latence_s),
  ];
  if (meta.modele) morceaux.push(meta.modele);
  morceaux.push(`N${meta.niveau}`);
  return morceaux.join(" · ");
}

export function extraitApercu(texte: string, max = 70): string {
  const sansBalises = String(texte ?? "").replace(/[*_`#>]+/g, "").replace(/\s+/g, " ");
  return tronquer(sansBalises, max);
}

export function tronquer(texte: string, max = 160): string {
  const propre = String(texte ?? "").replace(/\s+/g, " ").trim();
  if (propre.length <= max) return propre;
  return propre.slice(0, max).trimEnd() + "…";
}

export function filtrerSources(meta: Meta | null | undefined): SourceItem[] {
  if (!meta || !Array.isArray(meta.sources)) return [];
  return meta.sources
    .filter((s) => s && typeof s.id === "string")
    .map((s) => ({ id: s.id, extrait: typeof s.extrait === "string" ? s.extrait : "" }));
}

export function filtrerOffres(meta: Meta | null | undefined): OffreSource[] {
  if (!meta || !Array.isArray(meta.offres)) return [];
  return meta.offres.filter(
    (o): o is OffreSource => !!o && typeof o.code === "string" && o.code.length > 0,
  );
}

export function filtrerOutils(meta: Meta | null | undefined): string[] {
  if (!meta || !Array.isArray(meta.outils)) return [];
  return meta.outils.filter((o): o is string => typeof o === "string" && o.length > 0);
}

export function filtrerFichiers(meta: Meta | null | undefined): FichierArtefact[] {
  if (!meta || !Array.isArray(meta.fichiers)) return [];
  return meta.fichiers.filter(
    (f): f is FichierArtefact =>
      !!f && typeof f.url === "string" && typeof f.nom === "string" && f.url.length > 0,
  );
}

export function filtrerArtefacts(meta: Meta | null | undefined): string[] {
  if (!meta || !Array.isArray(meta.artefacts)) return [];
  return meta.artefacts.filter((a): a is string => typeof a === "string" && a.length > 0);
}

/** Formatte la date d'un message / conversation pour la sidebar. */
export function formatDateFr(horodatage: number): string {
  try {
    return new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" }).format(
      new Date(horodatage),
    );
  } catch {
    return "";
  }
}
