import { describe, expect, it } from "vitest";
import { APERCUS_CV, APERCUS_LETTRE } from "./lib/templates";
import { EFFORTS_RAISONNEMENT, TEMPLATES_CV, TEMPLATES_LETTRE } from "./lib/types";

describe("aperçus de templates", () => {
  it("décrit les 3 templates CV avec des variantes distinctes", () => {
    const valeurs = TEMPLATES_CV.map((t) => t.valeur).sort();
    expect(Object.keys(APERCUS_CV).sort()).toEqual(valeurs);

    const descriptions = new Set(Object.values(APERCUS_CV).map((s) => s.description));
    expect(descriptions.size).toBe(3);

    expect(APERCUS_CV.ats.accent).toBe("#000000");
    expect(APERCUS_CV.ats.corpsPt).toBe(11);
    expect(APERCUS_CV.ats.coordPt).toBe(11);
    expect(APERCUS_CV.ats.coordGris).toBe(false);
    expect(APERCUS_CV.ats.filet).toBe(false);
    expect(APERCUS_CV.moderne.accent).toBe("#1F4E79");
    expect(APERCUS_CV.moderne.corpsPt).toBe(10.5);
    expect(APERCUS_CV.moderne.coordPt).toBe(10.5);
    expect(APERCUS_CV.moderne.coordGris).toBe(true);
    expect(APERCUS_CV.moderne.filet).toBe(true);
    expect(APERCUS_CV.moderne.nomPt).toBeGreaterThan(APERCUS_CV.ats.nomPt);
    expect(APERCUS_CV.compact.accent).toBe("#000000");
    expect(APERCUS_CV.compact.corpsPt).toBe(9);
    expect(APERCUS_CV.compact.coordPt).toBe(8.5);
    expect(APERCUS_CV.compact.coordGris).toBe(true);
    expect(APERCUS_CV.compact.margeCm).toBeLessThan(APERCUS_CV.ats.margeCm);
    expect(APERCUS_CV.compact.titreGras).toBe(false);
  });

  it("décrit les 3 templates lettre avec des variantes distinctes", () => {
    const valeurs = TEMPLATES_LETTRE.map((t) => t.valeur).sort();
    expect(Object.keys(APERCUS_LETTRE).sort()).toEqual(valeurs);

    const descriptions = new Set(Object.values(APERCUS_LETTRE).map((s) => s.description));
    expect(descriptions.size).toBe(3);

    expect(APERCUS_LETTRE.classique.police).toBe("serif");
    expect(APERCUS_LETTRE.classique.accent).toBe("#000000");
    expect(APERCUS_LETTRE.classique.entetePt).toBe(13);
    expect(APERCUS_LETTRE.classique.corpsPt).toBe(11);
    expect(APERCUS_LETTRE.classique.formuleDroite).toBe(true);
    expect(APERCUS_LETTRE.classique.margeCm).toBeGreaterThan(APERCUS_LETTRE.moderne.margeCm);
    expect(APERCUS_LETTRE.moderne.police).toBe("sans");
    expect(APERCUS_LETTRE.moderne.accent).toBe("#1F4E79");
    expect(APERCUS_LETTRE.moderne.entetePt).toBe(18);
    expect(APERCUS_LETTRE.moderne.corpsPt).toBe(10.5);
    expect(APERCUS_LETTRE.moderne.filet).toBe(true);
    expect(APERCUS_LETTRE.moderne.objetAccent).toBe(true);
    expect(APERCUS_LETTRE.moderne.objetPlusGrand).toBe(true);
    expect(APERCUS_LETTRE.compact.accent).toBe("#000000");
    expect(APERCUS_LETTRE.compact.entetePt).toBe(11);
    expect(APERCUS_LETTRE.compact.corpsPt).toBe(9.5);
    expect(APERCUS_LETTRE.compact.margeCm).toBeLessThan(APERCUS_LETTRE.moderne.margeCm);
  });

  it("propose trois efforts de raisonnement, low en premier", () => {
    expect(EFFORTS_RAISONNEMENT.map((e) => e.valeur)).toEqual(["low", "medium", "high"]);
  });
});
