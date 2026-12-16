import { describe, expect, it } from "vitest";
import {
  filtrerArtefacts,
  filtrerFichiers,
  filtrerOffres,
  filtrerOutils,
  filtrerSources,
  formatCoutUsd,
  formatDuree,
  formatFooter,
  tronquer,
} from "./lib/format";
import { metaVide, normaliserMeta } from "./lib/store";

describe("formatage meta / footer", () => {
  it("formate le footer en français", () => {
    const meta = {
      ...metaVide(),
      tokens_in: 1234,
      tokens_out: 567,
      cout_usd: 0.0021,
      latence_s: 3.4,
      modele: "gpt-4o-mini",
      niveau: 2,
    };
    expect(formatFooter(meta)).toBe("1 234 tokens in · 567 out · 0,0021 $ · 3,4 s · gpt-4o-mini · N2");
  });

  it("formate les coûts et durées", () => {
    expect(formatCoutUsd(0.0021)).toBe("0,0021 $");
    expect(formatCoutUsd(2.5)).toBe("2,50 $");
    expect(formatCoutUsd(0)).toBe("0,0000 $");
    expect(formatDuree(12.345)).toBe("12,3 s");
  });

  it("tronque proprement les extraits", () => {
    expect(tronquer("court", 10)).toBe("court");
    expect(tronquer("a".repeat(30), 10)).toBe("aaaaaaaaaa…");
  });

  it("filtre les champs malformés d'une meta", () => {
    const meta = normaliserMeta({
      sources: [{ id: "O001§1", extrait: "extrait" }, { id: 3 }, null],
      outils: ["rechercher_offres", 4, ""],
      artefacts: ["lettre.md", null],
      fichiers: [{ chemin: "lettre.md", nom: "Lettre", url: "/api/artefacts/c_1/lettre.md" }, { url: 2 }],
      tokens_in: "12",
      tokens_out: 8,
      cout_usd: Number.NaN,
      latence_s: 1.5,
      modele: "m",
      niveau: 9,
      abstention: true,
      confirmation_demandee: "oui",
      erreur: "boom",
    });
    expect(filtrerSources(meta)).toEqual([{ id: "O001§1", extrait: "extrait" }]);
    expect(filtrerOutils(meta)).toEqual(["rechercher_offres"]);
    expect(filtrerArtefacts(meta)).toEqual(["lettre.md"]);
    expect(filtrerFichiers(meta)).toEqual([
      { chemin: "lettre.md", nom: "Lettre", url: "/api/artefacts/c_1/lettre.md" },
    ]);
    expect(meta.tokens_in).toBe(0);
    expect(meta.tokens_out).toBe(8);
    expect(meta.cout_usd).toBe(0);
    expect(meta.niveau).toBe(2);
    expect(meta.abstention).toBe(true);
    expect(meta.confirmation_demandee).toBe(false);
    expect(meta.erreur).toBe("boom");
  });

  it("filtre et normalise les offres citées, en refusant les URLs non http/https", () => {
    const meta = normaliserMeta({
      offres: [
        {
          code: " O084 ",
          titre: "Data Analyst",
          entreprise: "Acme",
          ville: "Paris",
          contrat: "CDI",
          url: "https://example.com/o/84",
          source: "france_travail",
          source_label: "France Travail",
          description: "desc",
        },
        {
          code: "O085",
          titre: "Dev",
          url: "javascript:alert(1)",
        },
        { code: "O086", titre: "Autre", url: "data:text/html,x" },
        { code: "", titre: "Sans code" },
        { code: 42 },
        null,
        "pas un objet",
      ],
    });
    expect(filtrerOffres(meta)).toHaveLength(3);
    const parCode = Object.fromEntries(filtrerOffres(meta).map((o) => [o.code, o]));
    expect(parCode.O084).toEqual({
      code: "O084",
      titre: "Data Analyst",
      entreprise: "Acme",
      ville: "Paris",
      contrat: "CDI",
      url: "https://example.com/o/84",
      source: "france_travail",
      source_label: "France Travail",
      description: "desc",
    });
    expect(parCode.O085.url).toBe("");
    expect(parCode.O086.url).toBe("");
    expect(filtrerOffres(metaVide())).toEqual([]);
    expect(filtrerOffres(null)).toEqual([]);
  });
});
