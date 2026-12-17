import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ajouterMessage,
  appliquerEtape,
  attacherCv,
  chargerPersistance,
  creerConversation,
  enregistrerMeta,
  estConversationVide,
  etatInitial,
  fusionnerConversation,
  lireFin,
  messagesUi,
  metaVide,
  normaliserEffortRaisonnement,
  normaliserEtat,
  normaliserReduireAnimations,
  normaliserTemplateCv,
  normaliserTemplateLettre,
  preparerNouvelleConversation,
  retirerCv,
  sauvegarderPersistance,
  selectionnerConversation,
  supprimerConversation,
  supprimerMetasConv,
  validerFichierCv,
} from "./lib/store";
import type { Etape, Etat } from "./lib/types";

describe("état de chat", () => {
  it("crée un état initial avec une conversation vide", () => {
    const etat = etatInitial();
    const ids = Object.keys(etat.conversations);
    expect(ids).toHaveLength(1);
    expect(ids[0]).toMatch(/^c_[0-9a-f]{12}$/);
    expect(etat.active_id).toBe(ids[0]);
    expect(etat.compteur).toBe(1);
    expect(etat.conversations[ids[0]].messages).toEqual([]);
    expect(etat.conversations[ids[0]].cv).toBeNull();
  });

  it("crée, sélectionne et supprime des conversations", () => {
    const depart = etatInitial();
    const premier = depart.active_id;
    const avecDeux = creerConversation(depart);
    expect(Object.keys(avecDeux.conversations)).toHaveLength(2);
    expect(avecDeux.active_id).not.toBe(premier);
    expect(avecDeux.compteur).toBe(2);

    const reselecte = selectionnerConversation(avecDeux, premier);
    expect(reselecte.active_id).toBe(premier);
    expect(selectionnerConversation(reselecte, "c_inconnu").active_id).toBe(premier);

    const apresSuppr = supprimerConversation(reselecte, premier);
    expect(Object.keys(apresSuppr.conversations)).toHaveLength(1);
    expect(apresSuppr.active_id).not.toBe(premier);

    const dernier = apresSuppr.active_id;
    const vide = supprimerConversation(apresSuppr, dernier);
    expect(Object.keys(vide.conversations)).toHaveLength(1);
    expect(vide.active_id).not.toBe(dernier);
    expect(vide.compteur).toBe(3);
    expect(vide.conversations[vide.active_id].messages).toEqual([]);
  });

  it("ajoute des messages et auto-titre depuis le premier message utilisateur", () => {
    let etat = etatInitial();
    const id = etat.active_id;
    etat = ajouterMessage(etat, id, "assistant", "bonjour");
    expect(etat.conversations[id].titre).toBe("Nouvelle conversation");
    etat = ajouterMessage(etat, id, "user", "  Trouve   moi des offres de data à Paris ");
    expect(etat.conversations[id].titre).toBe("Trouve moi des offres de data à Paris");
    const longue = "x".repeat(50);
    etat = creerConversation(etat);
    const id2 = etat.active_id;
    etat = ajouterMessage(etat, id2, "user", longue);
    expect(etat.conversations[id2].titre).toBe("x".repeat(40) + "…");
    etat = ajouterMessage(etat, id2, "user", "autre question");
    expect(etat.conversations[id2].titre).toBe("x".repeat(40) + "…");
    expect(etat.conversations[id2].messages).toHaveLength(2);
  });

  it("attache puis retire un CV personnalisé", () => {
    let etat = etatInitial();
    const id = etat.active_id;
    etat = attacherCv(etat, id, { nom: "cv_modele.docx", markdown: "# CV" });
    expect(etat.conversations[id].cv).toEqual({ nom: "cv_modele.docx", markdown: "# CV" });
    etat = retirerCv(etat, id);
    expect(etat.conversations[id].cv).toBeNull();
  });

  it("normalise un état corrompu ou invalide", () => {
    const depuisJson = normaliserEtat("{pas du json");
    expect(Object.keys(depuisJson.conversations)).toHaveLength(1);
    expect(depuisJson.compteur).toBe(1);

    const nettoye = normaliserEtat({
      conversations: {
        c_1: {
          id: "c_1",
          titre: "  ",
          messages: [{ role: "user", content: "salut" }, { role: "system", content: "x" }],
          memoire: "pas une liste",
          resume: 42,
          cv: { nom: "cv", markdown: "   " },
        },
      },
      active_id: "inconnu",
      compteur: -3,
    });
    expect(nettoye.active_id).toBe("c_1");
    expect(nettoye.compteur).toBe(0);
    expect(nettoye.conversations.c_1.titre).toBe("Nouvelle conversation");
    expect(nettoye.conversations.c_1.messages).toEqual([{ role: "user", content: "salut" }]);
    expect(nettoye.conversations.c_1.cv).toBeNull();
    expect(nettoye.conversations.c_1.resume).toBe("");
  });

  it("prépare une nouvelle conversation sans créer de vides en double", () => {
    const initial = etatInitial();
    expect(preparerNouvelleConversation(initial)).toBe(initial);

    let etat = ajouterMessage(initial, initial.active_id, "user", "question");
    const convUtile = etat.active_id;
    etat = preparerNouvelleConversation(etat);
    const convVide = etat.active_id;
    expect(Object.keys(etat.conversations)).toHaveLength(2);
    expect(convVide).not.toBe(convUtile);
    expect(estConversationVide(etat.conversations[convVide])).toBe(true);

    const spam = preparerNouvelleConversation(preparerNouvelleConversation(etat));
    expect(spam).toBe(etat);
    expect(Object.keys(spam.conversations)).toHaveLength(2);
    expect(spam.active_id).toBe(convVide);

    const depuisUtile = selectionnerConversation(spam, convUtile);
    const reutilisee = preparerNouvelleConversation(depuisUtile);
    expect(Object.keys(reutilisee.conversations)).toHaveLength(2);
    expect(reutilisee.active_id).toBe(convVide);
  });

  it("ne considère pas vide une conversation avec CV, mémoire ou résumé", () => {
    let etat = etatInitial();
    const conv = etat.active_id;
    const base = etat.conversations[conv];
    expect(estConversationVide(base)).toBe(true);
    expect(estConversationVide({ ...base, cv: { nom: "cv.pdf", markdown: "# CV" } })).toBe(false);
    expect(estConversationVide({ ...base, memoire: [{ role: "user", content: "x" }] })).toBe(false);
    expect(estConversationVide({ ...base, resume: "résumé" })).toBe(false);

    etat = attacherCv(etat, conv, { nom: "cv.pdf", markdown: "# CV" });
    const suivant = preparerNouvelleConversation(etat);
    expect(Object.keys(suivant.conversations)).toHaveLength(2);
    expect(suivant.active_id).not.toBe(conv);
  });

  it("fusionne la conversation serveur sans perdre une conversation créée pendant le stream", () => {
    const local = etatInitial();
    const convA = local.active_id;
    const avecB = creerConversation(local);
    const convB = avecB.active_id;
    const etatEnvoye = local;
    const serveur: Etat = {
      conversations: {
        [convA]: {
          ...etatEnvoye.conversations[convA],
          titre: "Titre serveur",
          messages: [
            { role: "user", content: "q" },
            { role: "assistant", content: "r" },
          ],
        },
      },
      active_id: convA,
      compteur: 1,
    };
    const fusion = fusionnerConversation(avecB, serveur, convA);
    expect(Object.keys(fusion.conversations).sort()).toEqual([convA, convB].sort());
    expect(fusion.active_id).toBe(convB);
    expect(fusion.conversations[convA].titre).toBe("Titre serveur");
    expect(fusion.conversations[convA].messages).toHaveLength(2);
    expect(fusion.compteur).toBe(2);
  });

  it("ne réécrase pas sélection, CV et suppression faites pendant le stream", () => {
    // État envoyé au serveur : convA active, convC existante.
    let local = etatInitial();
    const convA = local.active_id;
    local = creerConversation(local); // convC
    const convC = local.active_id;
    local = selectionnerConversation(local, convA);
    const etatEnvoye = local;

    // Pendant le stream : sélection de convC, CV sur convC, nouvelle convB, suppression de convC.
    local = creerConversation(local); // convB active
    const convB = local.active_id;
    local = attacherCv(local, convB, { nom: "cv_local.pdf", markdown: "# CV local" });
    local = supprimerConversation(local, convC);
    expect(convC in local.conversations).toBe(false);

    // fin.etat construit depuis etatEnvoye (convA + convC, active_id convA, sans convB).
    const serveur: Etat = {
      conversations: {
        ...etatEnvoye.conversations,
        [convA]: {
          ...etatEnvoye.conversations[convA],
          titre: "Titre serveur",
          messages: [
            { role: "user", content: "q" },
            { role: "assistant", content: "r" },
          ],
        },
      },
      active_id: convA,
      compteur: etatEnvoye.compteur,
    };
    const fusion = fusionnerConversation(local, serveur, convA);
    expect(fusion.active_id).toBe(convB);
    expect(convB in fusion.conversations).toBe(true);
    expect(fusion.conversations[convB].cv).toEqual({ nom: "cv_local.pdf", markdown: "# CV local" });
    expect(convC in fusion.conversations).toBe(false);
    expect(fusion.conversations[convA].titre).toBe("Titre serveur");
    expect(fusion.conversations[convA].messages).toHaveLength(2);
    expect(fusion.compteur).toBe(local.compteur);
  });

  it("conserve un CV attaché ou retiré sur la conversation streamée pendant le stream", () => {
    let local = etatInitial();
    const convA = local.active_id;
    local = attacherCv(local, convA, { nom: "ancien.pdf", markdown: "# ancien" });
    const etatEnvoye = local;
    local = retirerCv(local, convA);
    const serveur: Etat = {
      conversations: {
        ...etatEnvoye.conversations,
        [convA]: {
          ...etatEnvoye.conversations[convA],
          messages: [{ role: "assistant", content: "r" }],
        },
      },
      active_id: convA,
      compteur: 1,
    };
    const fusion = fusionnerConversation(local, serveur, convA);
    expect(fusion.conversations[convA].cv).toBeNull();
    expect(fusion.conversations[convA].messages).toEqual([{ role: "assistant", content: "r" }]);

    const avecCv = attacherCv(fusion, convA, { nom: "nouveau.md", markdown: "# nouveau" });
    const fusion2 = fusionnerConversation(avecCv, serveur, convA);
    expect(fusion2.conversations[convA].cv).toEqual({ nom: "nouveau.md", markdown: "# nouveau" });
  });

  it("ne fait pas réapparaître la conversation streamée supprimée pendant le stream", () => {
    let local = etatInitial();
    const convA = local.active_id;
    const etatEnvoye = local;
    local = creerConversation(local); // convB active
    const convB = local.active_id;
    local = supprimerConversation(local, convA);
    expect(convA in local.conversations).toBe(false);

    const serveur: Etat = {
      conversations: {
        ...etatEnvoye.conversations,
        [convA]: {
          ...etatEnvoye.conversations[convA],
          messages: [
            { role: "user", content: "q" },
            { role: "assistant", content: "r" },
          ],
        },
      },
      active_id: convA,
      compteur: 1,
    };
    const fusion = fusionnerConversation(local, serveur, convA);
    expect(convA in fusion.conversations).toBe(false);
    expect(Object.keys(fusion.conversations)).toEqual([convB]);
    expect(fusion.active_id).toBe(convB);
    expect(fusion.compteur).toBe(local.compteur);
  });
});

describe("étapes d'outils", () => {
  it("remplace un outil en cours par son résultat et compacte les statuts consécutifs", () => {
    let etapes: Etape[] = [];
    etapes = appliquerEtape(etapes, { type: "statut", texte: "Recherche…" });
    etapes = appliquerEtape(etapes, { type: "statut", texte: "Analyse…" });
    expect(etapes).toEqual([{ type: "statut", texte: "Analyse…" }]);

    etapes = appliquerEtape(etapes, {
      type: "outil",
      nom: "rechercher_offres",
      statut: "debut",
      resume: "data Paris",
    });
    etapes = appliquerEtape(etapes, {
      type: "outil",
      nom: "rechercher_offres",
      statut: "ok",
      resume: "3 offres",
    });
    expect(etapes).toHaveLength(2);
    expect(etapes[1]).toMatchObject({ type: "outil", nom: "rechercher_offres", statut: "ok", resume: "3 offres" });

    etapes = appliquerEtape(etapes, {
      type: "outil",
      nom: "mettre_a_jour_suivi",
      statut: "refus",
      resume: "écriture refusée",
    });
    etapes = appliquerEtape(etapes, {
      type: "outil",
      nom: "rechercher_offres",
      statut: "debut",
      resume: "encore",
    });
    expect(etapes).toHaveLength(4);
  });
});

describe("persistance localStorage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("retombe sur un état par défaut si le JSON est corrompu", () => {
    const p = chargerPersistance("{corrompu");
    expect(Object.keys(p.etat.conversations)).toHaveLength(1);
    expect(p.niveau).toBe(2);
    expect(p.theme).toBeNull();
    expect(p.templateCv).toBe("ats");
    expect(p.templateLettre).toBe("classique");
    expect(p.effortRaisonnement).toBe("low");
    expect(p.reduireAnimations).toBe(false);
    expect(p.metas).toEqual({});
    const vide = chargerPersistance(null);
    expect(vide.niveau).toBe(2);
    expect(vide.templateCv).toBe("ats");
    expect(vide.templateLettre).toBe("classique");
    expect(vide.theme).toBeNull();
    expect(vide.effortRaisonnement).toBe("low");
    expect(vide.reduireAnimations).toBe(false);
  });

  it("normalise l'effort de raisonnement et la réduction des animations", () => {
    expect(normaliserEffortRaisonnement("low")).toBe("low");
    expect(normaliserEffortRaisonnement("medium")).toBe("medium");
    expect(normaliserEffortRaisonnement("high")).toBe("high");
    expect(normaliserEffortRaisonnement("max")).toBe("low");
    expect(normaliserEffortRaisonnement(1)).toBe("low");
    expect(normaliserEffortRaisonnement(null)).toBe("low");
    expect(normaliserEffortRaisonnement(undefined)).toBe("low");

    expect(normaliserReduireAnimations(true)).toBe(true);
    expect(normaliserReduireAnimations(false)).toBe(false);
    expect(normaliserReduireAnimations("true")).toBe(false);
    expect(normaliserReduireAnimations(1)).toBe(false);
    expect(normaliserReduireAnimations(null)).toBe(false);
    expect(normaliserReduireAnimations(undefined)).toBe(false);

    // Ancien localStorage sans les champs : defaults.
    const absent = chargerPersistance(JSON.stringify({ etat: etatInitial() }));
    expect(absent.effortRaisonnement).toBe("low");
    expect(absent.reduireAnimations).toBe(false);

    // Valeurs valides relues.
    const valide = chargerPersistance(
      JSON.stringify({
        etat: etatInitial(),
        effortRaisonnement: "high",
        reduireAnimations: true,
      }),
    );
    expect(valide.effortRaisonnement).toBe("high");
    expect(valide.reduireAnimations).toBe(true);

    // Valeurs invalides : defaults stricts.
    const invalide = chargerPersistance(
      JSON.stringify({
        etat: etatInitial(),
        effortRaisonnement: "extreme",
        reduireAnimations: "oui",
      }),
    );
    expect(invalide.effortRaisonnement).toBe("low");
    expect(invalide.reduireAnimations).toBe(false);
  });

  it("persiste et relit effort et réduction des animations avec la clé existante", () => {
    const donnees = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (cle: string) => donnees.get(cle) ?? null,
      setItem: (cle: string, valeur: string) => {
        donnees.set(cle, valeur);
      },
    });
    const base = chargerPersistance(null);
    expect(() =>
      sauvegarderPersistance({
        ...base,
        effortRaisonnement: "medium",
        reduireAnimations: true,
      }),
    ).not.toThrow();
    expect(donnees.has("jobpilot_chat_state_v1")).toBe(true);
    const relu = chargerPersistance();
    expect(relu.effortRaisonnement).toBe("medium");
    expect(relu.reduireAnimations).toBe(true);
    expect(relu.niveau).toBe(2);
    expect(relu.templateCv).toBe("ats");
    expect(relu.templateLettre).toBe("classique");
    expect(relu.theme).toBeNull();
  });

  it("relit un état persisté valide et normalise niveau/thème/meta", () => {
    const depart = etatInitial();
    const etat = ajouterMessage(depart, depart.active_id, "user", "bonjour");
    const convId = etat.active_id;
    const meta = { ...metaVide(), tokens_in: 10, niveau: 2 };
    const raw = JSON.stringify({
      etat,
      metas: {
        [convId]: {
          "1": { ...meta, etapes: [{ type: "outil", nom: "x", statut: "ok", resume: "r" }] },
          mauvaise: { tokens_in: 5 },
        },
        pasuneconv: 12,
      },
      niveau: 3,
      theme: "dark",
    });
    const p = chargerPersistance(raw);
    expect(p.etat.active_id).toBe(convId);
    expect(p.etat.conversations[convId].messages[0].content).toBe("bonjour");
    expect(p.niveau).toBe(3);
    expect(p.theme).toBe("dark");
    expect(Object.keys(p.metas)).toEqual([convId]);
    expect(p.metas[convId]["1"].tokens_in).toBe(10);
    expect(p.metas[convId]["1"].etapes).toEqual([{ type: "outil", nom: "x", statut: "ok", resume: "r" }]);
    expect(p.metas[convId]["mauvaise"]).toBeUndefined();

    const invalide = chargerPersistance(JSON.stringify({ etat, niveau: 7, theme: "bleu" }));
    expect(invalide.niveau).toBe(2);
    expect(invalide.theme).toBeNull();
  });

  it("normalise et persiste les templates de CV et de lettre", () => {
    expect(normaliserTemplateCv("ats")).toBe("ats");
    expect(normaliserTemplateCv("moderne")).toBe("moderne");
    expect(normaliserTemplateCv("compact")).toBe("compact");
    expect(normaliserTemplateCv("inconnu")).toBe("ats");
    expect(normaliserTemplateCv(42)).toBe("ats");
    expect(normaliserTemplateCv(undefined)).toBe("ats");
    expect(normaliserTemplateLettre("classique")).toBe("classique");
    expect(normaliserTemplateLettre("moderne")).toBe("moderne");
    expect(normaliserTemplateLettre("compact")).toBe("compact");
    expect(normaliserTemplateLettre("ats")).toBe("classique");
    expect(normaliserTemplateLettre(null)).toBe("classique");

    // Ancien localStorage sans les champs : defaults.
    const absent = chargerPersistance(JSON.stringify({ etat: etatInitial() }));
    expect(absent.templateCv).toBe("ats");
    expect(absent.templateLettre).toBe("classique");

    // JSON corrompu : defaults.
    const corrompu = chargerPersistance("{corrompu");
    expect(corrompu.templateCv).toBe("ats");
    expect(corrompu.templateLettre).toBe("classique");

    // Valeurs valides relues.
    const valide = chargerPersistance(
      JSON.stringify({ etat: etatInitial(), templateCv: "compact", templateLettre: "moderne" }),
    );
    expect(valide.templateCv).toBe("compact");
    expect(valide.templateLettre).toBe("moderne");

    // Valeurs invalides : defaults.
    const invalide = chargerPersistance(
      JSON.stringify({ etat: etatInitial(), templateCv: "x", templateLettre: 3 }),
    );
    expect(invalide.templateCv).toBe("ats");
    expect(invalide.templateLettre).toBe("classique");
  });

  it("enregistre et supprime les meta par conversation", () => {
    const metas1 = enregistrerMeta({}, "c_1", 1, { ...metaVide(), tokens_in: 3 });
    const metas2 = enregistrerMeta(metas1, "c_1", 3, { ...metaVide(), tokens_in: 4 });
    expect(Object.keys(metas2.c_1)).toEqual(["1", "3"]);
    expect(supprimerMetasConv(metas2, "c_1")).toEqual({});
    expect(supprimerMetasConv(metas2, "absent")).toBe(metas2);
  });
});

describe("fin de tour et messages UI", () => {
  it("lit fin.data et propage l'erreur dans meta", () => {
    const fin = lireFin({
      etat: null,
      conv_id: "c_1",
      message: "⚠️ Erreur : boom",
      footer: "",
      meta: { tokens_in: 12, outils: ["rechercher_offres"] },
      erreur: "boom",
    });
    expect(fin).not.toBeNull();
    expect(fin?.erreur).toBe("boom");
    expect(fin?.meta.erreur).toBe("boom");
    expect(fin?.meta.tokens_in).toBe(12);
    expect(fin?.meta.outils).toEqual(["rechercher_offres"]);
    expect(fin?.etat).toBeNull();
    expect(lireFin("nope")).toBeNull();
  });

  it("expose les messages de la conversation active avec le stream en superposition", () => {
    let etat = etatInitial();
    const id = etat.active_id;
    etat = ajouterMessage(etat, id, "user", "question");
    const meta = { ...metaVide(), tokens_in: 5 };
    const metas = enregistrerMeta({}, id, 0, meta);
    const sansLive = messagesUi(etat, metas, null);
    expect(sansLive).toHaveLength(1);
    expect(sansLive[0].id).toBe(`${id}-m0`);
    expect(sansLive[0].extras?.tokens_in).toBe(5);

    const avecLive = messagesUi(etat, metas, {
      convId: id,
      assistant: "réponse partielle",
      etapes: [{ type: "statut", texte: "Recherche…" }],
      erreur: "",
      running: true,
    });
    expect(avecLive).toHaveLength(2);
    expect(avecLive[1]).toMatchObject({
      role: "assistant",
      content: "réponse partielle",
      streaming: true,
    });
    expect(avecLive[1].etapes).toHaveLength(1);

    // Un stream dans une autre conversation n'apparaît pas dans la conversation active
    const autre = messagesUi(etat, metas, {
      convId: "c_autre",
      assistant: "x",
      etapes: [],
      erreur: "",
      running: true,
    });
    expect(autre).toHaveLength(1);
  });

  it("valide la taille et l'extension des fichiers CV", () => {
    const pdf = new File(["contenu"], "cv.pdf", { type: "application/pdf" });
    expect(validerFichierCv(pdf)).toBeNull();
    const exe = new File(["x"], "virus.exe");
    expect(validerFichierCv(exe)).toContain("Format non pris en charge");
    const gros = new File([new Uint8Array(5 * 1024 * 1024 + 1)], "cv.pdf");
    expect(validerFichierCv(gros)).toContain("trop volumineux");
  });
});
