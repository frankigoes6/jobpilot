import { describe, expect, it } from "vitest";
import { segmenterTexte, urlOffreValide } from "./lib/offres";
import type { OffreSource } from "./lib/types";

function offre(code: string, extra: Partial<OffreSource> = {}): OffreSource {
  return {
    code,
    titre: `Poste ${code}`,
    entreprise: "Acme",
    ville: "Paris",
    contrat: "CDD",
    url: `https://example.com/offres/${code}`,
    source: "france_travail",
    source_label: "France Travail",
    description: "",
    ...extra,
  };
}

describe("segmenterTexte", () => {
  const offres = [offre("O084"), offre("L001"), offre("O051")];

  it("détecte un code d'offre connu dans un texte simple", () => {
    const segments = segmenterTexte("Voir l'offre O084 pour ce poste.", offres);
    expect(segments).toEqual([
      { type: "texte", texte: "Voir l'offre " },
      { type: "offre", texte: "O084", offre: offres[0] },
      { type: "texte", texte: " pour ce poste." },
    ]);
  });

  it("détecte les codes dans une ligne de tableau Markdown", () => {
    const segments = segmenterTexte("| O084 | Data Analyst | Acme |", offres);
    expect(segments.filter((s) => s.type === "offre").map((s) => s.texte)).toEqual(["O084"]);
    expect(segments.map((s) => s.texte).join("")).toBe("| O084 | Data Analyst | Acme |");
  });

  it("ne transforme pas une citation RAG [O051§2]", () => {
    const segments = segmenterTexte("Selon [O051§2], le poste est ouvert.", offres);
    expect(segments).toHaveLength(1);
    expect(segments[0]).toEqual({ type: "texte", texte: "Selon [O051§2], le poste est ouvert." });
  });

  it("ne transforme pas un code inconnu", () => {
    const segments = segmenterTexte("Voir O999 et Z123.", offres);
    expect(segments).toHaveLength(1);
    expect(segments[0].type).toBe("texte");
  });

  it("ne transforme pas un code dans du code inline", () => {
    const segments = segmenterTexte("Code `O084` à ignorer, mais O084 dehors.", offres);
    expect(segments.filter((s) => s.type === "offre").map((s) => s.texte)).toEqual(["O084"]);
    expect(segments.map((s) => s.texte).join("")).toBe("Code `O084` à ignorer, mais O084 dehors.");
  });

  it("gère L001 et les codes futurs sans offre connue", () => {
    const segments = segmenterTexte("L001 puis A123", offres);
    expect(segments.filter((s) => s.type === "offre").map((s) => s.texte)).toEqual(["L001"]);
  });

  it("valide uniquement les URLs http/https", () => {
    expect(urlOffreValide("https://example.com")).toBe(true);
    expect(urlOffreValide("http://example.com")).toBe(true);
    expect(urlOffreValide("javascript:alert(1)")).toBe(false);
    expect(urlOffreValide("data:text/html,x")).toBe(false);
    expect(urlOffreValide("")).toBe(false);
  });
});
