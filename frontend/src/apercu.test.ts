import { describe, expect, it } from "vitest";
import { extraitApercu } from "./lib/format";

describe("aperçu des conversations", () => {
  it("retire les marqueurs Markdown et compacte les espaces", () => {
    expect(extraitApercu("**Lettre rédigée** pour `O071`\n\n# Titre > suite")).toBe(
      "Lettre rédigée pour O071 Titre suite",
    );
  });
});
