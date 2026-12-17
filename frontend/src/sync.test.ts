import { describe, expect, it } from "vitest";
import {
  calculerDiffSync,
  clePayloadSync,
  conversationsEnvoyables,
  depuisServeur,
  estConversationUtile,
} from "./lib/sync";
import {
  ajouterMessage,
  attacherCv,
  creerConversation,
  enregistrerMeta,
  etatInitial,
  metaVide,
  normaliserMeta,
} from "./lib/store";
import type { Conversation, ConversationServeur, Etat } from "./lib/types";

function convAvecMessage(id: string, texte = "bonjour"): Conversation {
  return {
    id,
    titre: "Titre",
    messages: [{ role: "user", content: texte }],
    memoire: [],
    resume: "",
    cv: null,
  };
}

function record(id: string, conversation: Conversation, metas = {}): ConversationServeur {
  return {
    id,
    titre: conversation.titre,
    updated_at: 1,
    conversation,
    metas: metas as ConversationServeur["metas"],
  };
}

describe("conversations utiles", () => {
  it("exclut les conversations vides et garde celles avec messages ou CV", () => {
    let etat = etatInitial();
    const vide = etat.active_id;
    expect(estConversationUtile(etat.conversations[vide])).toBe(false);

    etat = creerConversation(etat);
    const avecCv = etat.active_id;
    etat = attacherCv(etat, avecCv, { nom: "cv.pdf", markdown: "# CV" });
    expect(estConversationUtile(etat.conversations[avecCv])).toBe(true);

    etat = ajouterMessage(etat, vide, "user", "question");
    expect(conversationsEnvoyables(etat).map((c) => c.id).sort()).toEqual([vide, avecCv].sort());
  });
});

describe("depuisServeur", () => {
  it("remplace les conversations locales par celles du serveur et leur metas", () => {
    let local = etatInitial();
    const idLocal = local.active_id;
    local = ajouterMessage(local, idLocal, "user", "local");
    const metasLocal = enregistrerMeta({}, idLocal, 0, { ...metaVide(), tokens_in: 99 });

    const convS = convAvecMessage("c_serveur");
    const metaS = { ...metaVide(), tokens_in: 12 };
    const res = depuisServeur(local, metasLocal, [record("c_serveur", convS, { "0": metaS })]);

    expect(res).not.toBeNull();
    expect(Object.keys(res!.etat.conversations)).toEqual(["c_serveur"]);
    expect(res!.etat.active_id).toBe("c_serveur");
    expect(res!.etat.conversations.c_serveur.messages[0].content).toBe("bonjour");
    expect(res!.metas.c_serveur["0"].tokens_in).toBe(12);
    expect(res!.metas[idLocal]).toBeUndefined();
    expect(res!.change).toBe(true);
    expect(res!.derniers.c_serveur).toBe(clePayloadSync(convS, { "0": { ...metaS } }));
  });

  it("conserve un active_id local encore présent sur le serveur", () => {
    const local: Etat = {
      conversations: { c_1: convAvecMessage("c_1"), c_2: convAvecMessage("c_2") },
      active_id: "c_2",
      compteur: 2,
    };
    const res = depuisServeur(local, {}, [
      record("c_1", convAvecMessage("c_1")),
      record("c_2", convAvecMessage("c_2")),
    ]);
    expect(res!.etat.active_id).toBe("c_2");
    expect(res!.change).toBe(false);
  });

  it("choisit la première conversation si l'active_id local n'existe plus", () => {
    const local = etatInitial();
    const res = depuisServeur(local, {}, [
      record("c_a", convAvecMessage("c_a")),
      record("c_b", convAvecMessage("c_b")),
    ]);
    expect(res!.etat.active_id).toBe("c_a");
  });

  it("remplace sans option une conversation active vide absente du serveur", () => {
    let local = etatInitial();
    const convA = local.active_id;
    local = ajouterMessage(local, convA, "user", "question");
    local = creerConversation(local);
    const convB = local.active_id;

    const res = depuisServeur(local, {}, [record(convA, convAvecMessage(convA, "question"))]);
    expect(res).not.toBeNull();
    expect(Object.keys(res!.etat.conversations)).toEqual([convA]);
    expect(res!.etat.active_id).toBe(convA);
    expect(convB in res!.etat.conversations).toBe(false);
  });

  it("conserve l'active vide avec l'option et fusionne les mises à jour serveur", () => {
    let local = etatInitial();
    const convA = local.active_id;
    local = ajouterMessage(local, convA, "user", "question");
    local = creerConversation(local);
    const convB = local.active_id;
    const metasLocal = enregistrerMeta({}, convB, 0, { ...metaVide(), tokens_in: 7 });

    const res = depuisServeur(
      local,
      metasLocal,
      [
        record(convA, convAvecMessage(convA, "question modifiée")),
        record("c_autre", convAvecMessage("c_autre")),
      ],
      { conserverActiveVide: true },
    );
    expect(res).not.toBeNull();
    expect(Object.keys(res!.etat.conversations).sort()).toEqual([convA, convB, "c_autre"].sort());
    expect(res!.etat.active_id).toBe(convB);
    expect(res!.etat.conversations[convB]).toEqual(local.conversations[convB]);
    expect(res!.etat.conversations[convA].messages[0].content).toBe("question modifiée");
    expect(res!.metas[convB]).toEqual(metasLocal[convB]);
    expect(res!.derniers[convB]).toBeUndefined();
    expect(res!.change).toBe(true);
  });

  it("conserve l'active vide sans marquer de changement si le serveur est identique", () => {
    let local = etatInitial();
    const convA = local.active_id;
    local = ajouterMessage(local, convA, "user", "question");
    local = creerConversation(local);
    const convB = local.active_id;

    const res = depuisServeur(
      local,
      {},
      [record(convA, local.conversations[convA])],
      { conserverActiveVide: true },
    );
    expect(res).not.toBeNull();
    expect(res!.etat.active_id).toBe(convB);
    expect(res!.etat.conversations[convB]).toBeDefined();
    expect(res!.change).toBe(false);
  });

  it("ne conserve pas une active utile absente du serveur", () => {
    let local = etatInitial();
    const convA = local.active_id;
    local = ajouterMessage(local, convA, "user", "question");

    const res = depuisServeur(
      local,
      {},
      [record("c_serveur", convAvecMessage("c_serveur"))],
      { conserverActiveVide: true },
    );
    expect(res).not.toBeNull();
    expect(Object.keys(res!.etat.conversations)).toEqual(["c_serveur"]);
    expect(res!.etat.active_id).toBe("c_serveur");
  });

  it("renvoie null pour une liste vide ou invalide", () => {
    const local = etatInitial();
    expect(depuisServeur(local, {}, [])).toBeNull();
    expect(depuisServeur(local, {}, [{ id: "", titre: "", updated_at: 0, conversation: null as never, metas: {} }])).toBeNull();
  });
});

describe("calculerDiffSync", () => {
  it("pousse les conversations utiles nouvelles ou modifiées, ignore les vides", () => {
    let etat = etatInitial();
    const vide = etat.active_id;
    etat = creerConversation(etat);
    const convId = etat.active_id;
    etat = ajouterMessage(etat, convId, "user", "question");
    const metas = enregistrerMeta({}, convId, 0, { ...metaVide(), tokens_in: 3 });

    const diff = calculerDiffSync(etat, metas, {});
    expect(diff.puts.map((p) => p.id)).toEqual([convId]);
    expect(diff.puts[0].payload.metas).toEqual(metas[convId]);
    expect(diff.puts.some((p) => p.id === vide)).toBe(false);
    expect(diff.suppressions).toEqual([]);
  });

  it("ne renvoie rien quand le payload est déjà synchronisé", () => {
    let etat = etatInitial();
    const id = etat.active_id;
    etat = ajouterMessage(etat, id, "user", "question");
    const metas = enregistrerMeta({}, id, 0, { ...metaVide(), tokens_in: 3 });
    const cle = clePayloadSync(etat.conversations[id], metas[id]);
    const diff = calculerDiffSync(etat, metas, { [id]: cle });
    expect(diff.puts).toEqual([]);
    expect(diff.suppressions).toEqual([]);
  });

  it("détecte modification de conversation, de metas et suppression", () => {
    let etat = etatInitial();
    const id = etat.active_id;
    etat = ajouterMessage(etat, id, "user", "question");
    const metas = {};
    const cle = clePayloadSync(etat.conversations[id], {});
    expect(calculerDiffSync(etat, metas, { [id]: cle }).puts).toHaveLength(0);

    const etatModifie = ajouterMessage(etat, id, "assistant", "réponse");
    expect(calculerDiffSync(etatModifie, metas, { [id]: cle }).puts).toHaveLength(1);

    const metasModifie = enregistrerMeta({}, id, 1, { ...metaVide(), tokens_in: 8 });
    const diffMetas = calculerDiffSync(etat, metasModifie, { [id]: cle });
    expect(diffMetas.puts).toHaveLength(1);
    expect(diffMetas.puts[0].payload.metas).toEqual(metasModifie[id]);

    const etatSupprime: Etat = {
      conversations: {},
      active_id: "",
      compteur: 1,
    };
    const diffSuppr = calculerDiffSync(etatSupprime, {}, { [id]: cle, c_autre: "x" });
    expect(diffSuppr.suppressions.sort()).toEqual(["c_autre", id].sort());
    expect(diffSuppr.puts).toEqual([]);
  });

  it("envoie un objet metas vide si aucun meta pour la conversation", () => {
    let etat = etatInitial();
    const id = etat.active_id;
    etat = ajouterMessage(etat, id, "user", "question");
    const diff = calculerDiffSync(etat, {}, {});
    expect(diff.puts[0].payload.metas).toEqual({});
  });
});

describe("sérialisation meta", () => {
  it("normaliserMeta conserve les champs et ajoute offres par défaut", () => {
    const meta = normaliserMeta({ sources: [{ id: "O001§1", extrait: "x" }], tokens_in: 4 });
    expect(meta.sources).toEqual([{ id: "O001§1", extrait: "x" }]);
    expect(meta.offres).toEqual([]);
    expect(meta.tokens_in).toBe(4);
    expect(normaliserMeta(null).offres).toEqual([]);
  });
});
