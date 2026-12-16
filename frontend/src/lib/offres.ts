import type { OffreSource } from "./types";

export function urlOffreValide(url: unknown): boolean {
  return typeof url === "string" && /^https?:\/\//i.test(url.trim());
}

export interface SegmentOffre {
  type: "texte" | "offre";
  texte: string;
  offre?: OffreSource;
}

function plagesCodeInline(texte: string): Array<[number, number]> {
  const plages: Array<[number, number]> = [];
  const re = /`[^`\n]*`/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(texte))) {
    plages.push([m.index, m.index + m[0].length]);
  }
  return plages;
}

/**
 * Découpe un texte en segments texte / code d'offre connu.
 * Ne transforme pas les codes suivis de § (citations [O084§2]) ni ceux en code inline.
 */
export function segmenterTexte(texte: string, offres: OffreSource[]): SegmentOffre[] {
  if (!texte) return [];
  const parCode = new Map<string, OffreSource>();
  for (const o of offres ?? []) {
    if (o && typeof o.code === "string" && o.code) parCode.set(o.code, o);
  }
  if (parCode.size === 0) return [{ type: "texte", texte }];

  const codeInline = plagesCodeInline(texte);
  const dansCode = (debut: number, fin: number) =>
    codeInline.some(([d, f]) => debut < f && fin > d);

  const segments: SegmentOffre[] = [];
  const re = /\b[A-Z]\d{3}\b/g;
  let dernier = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(texte))) {
    const code = m[0];
    const fin = m.index + code.length;
    if (texte[fin] === "§") continue;
    const offre = parCode.get(code);
    if (!offre) continue;
    if (dansCode(m.index, fin)) continue;
    if (m.index > dernier) {
      segments.push({ type: "texte", texte: texte.slice(dernier, m.index) });
    }
    segments.push({ type: "offre", texte: code, offre });
    dernier = fin;
  }
  if (segments.length === 0) return [{ type: "texte", texte }];
  if (dernier < texte.length) segments.push({ type: "texte", texte: texte.slice(dernier) });
  return segments;
}

export function libelleOffre(code: string, offre: OffreSource): string {
  const titre = offre.titre || "offre";
  const entreprise = offre.entreprise ? ` (${offre.entreprise})` : "";
  const source = offre.source_label ? ` sur ${offre.source_label}` : "";
  return `Voir l'offre ${code} : ${titre}${entreprise}${source}`;
}

export function detailsOffre(offre: OffreSource): string {
  return [offre.titre, offre.entreprise, offre.contrat, offre.ville].filter(Boolean).join(" · ");
}
