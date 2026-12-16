import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Markdown } from "./components/Markdown";
import type { OffreSource } from "./lib/types";

const offre: OffreSource = {
  code: "O084",
  titre: "Data Analyst",
  entreprise: "Acme",
  ville: "Paris",
  contrat: "CDI",
  url: "https://example.com/O084",
  source: "france_travail",
  source_label: "France Travail",
  description: "",
};

const sansUrl: OffreSource = { ...offre, code: "O051", url: "" };

function rendre(contenu: string, offres?: OffreSource[]): string {
  return renderToStaticMarkup(createElement(Markdown, { contenu, offres }));
}

describe("Markdown avec offres", () => {
  it("rend les badges cliquables sans casser code inline, liens et citations RAG", () => {
    const html = rendre(
      "Voir O084, [O051§2], `O084` et [lien O084](https://x.test).\n\n| Code |\n| --- |\n| O084 |",
      [offre, sansUrl],
    );
    expect(html).toContain('href="https://example.com/O084"');
    expect(html).toContain('rel="noopener noreferrer"');
    expect(html).toContain("O051§2");
    expect(html).toContain('<a href="https://x.test"');
    expect(html).toContain("<table>");
    expect((html.match(/class="offre-badge/g) ?? []).length).toBe(2);
    expect(html).not.toContain('href=""');
  });

  it("affiche un badge non cliquable si l'offre n'a pas d'URL valide", () => {
    const html = rendre("Offre O051.", [sansUrl]);
    expect(html).toContain("offre-badge");
    expect(html).not.toContain("<a ");
    expect(html).toContain("Data Analyst");
  });

  it("ne transforme rien sans métadonnées d'offres", () => {
    const html = rendre("Offre O084.");
    expect(html).not.toContain("offre-badge");
    expect(html).toContain("O084");
  });
});
