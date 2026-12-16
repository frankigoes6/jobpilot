import { afterEach, describe, expect, it, vi } from "vitest";
import { CLE_SIDEBAR_REPLIEE, lireSidebarRepliee, sauvegarderSidebarRepliee } from "./lib/sidebar";

function fauxStockage() {
  const donnees = new Map<string, string>();
  return {
    donnees,
    getItem: (cle: string) => donnees.get(cle) ?? null,
    setItem: (cle: string, valeur: string) => {
      donnees.set(cle, valeur);
    },
  };
}

describe("persistance de la sidebar", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lit et écrit l'état replié dans localStorage", () => {
    const stockage = fauxStockage();
    vi.stubGlobal("localStorage", stockage);
    expect(lireSidebarRepliee()).toBe(false);
    sauvegarderSidebarRepliee(true);
    expect(stockage.donnees.get(CLE_SIDEBAR_REPLIEE)).toBe("1");
    expect(lireSidebarRepliee()).toBe(true);
    sauvegarderSidebarRepliee(false);
    expect(lireSidebarRepliee()).toBe(false);
  });

  it("retombe sur false si le stockage lève une erreur ou est absent", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("refusé");
      },
      setItem: () => {
        throw new Error("refusé");
      },
    });
    expect(lireSidebarRepliee()).toBe(false);
    expect(() => sauvegarderSidebarRepliee(true)).not.toThrow();
  });
});
