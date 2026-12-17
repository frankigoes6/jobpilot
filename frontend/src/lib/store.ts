import type {
  ChatMessage,
  Conversation,
  ConversationCv,
  EffortRaisonnement,
  Etat,
  Etape,
  EtapeOutil,
  FinData,
  Live,
  Meta,
  MetaStockee,
  Metas,
  MetasConv,
  Niveau,
  OffreSource,
  OutilStatut,
  Role,
  TemplateCv,
  TemplateLettre,
  Theme,
  UiMessage,
} from "./types";

export const STORAGE_KEY = "jobpilot_chat_state_v1";
export const TITRE_DEFAUT = "Nouvelle conversation";
export const LONGUEUR_TITRE = 40;
export const NIVEAU_DEFAUT: Niveau = 2;
export const TEMPLATE_CV_DEFAUT: TemplateCv = "ats";
export const TEMPLATE_LETTRE_DEFAUT: TemplateLettre = "classique";
export const EFFORT_RAISONNEMENT_DEFAUT: EffortRaisonnement = "low";
export const TAILLE_CV_MAX = 5 * 1024 * 1024;
export const EXTENSIONS_CV = [".pdf", ".docx", ".txt", ".md", ".markdown"];

function estObjet(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

export function nouvelId(): string {
  const octets = new Uint8Array(6);
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    crypto.getRandomValues(octets);
  } else {
    for (let i = 0; i < octets.length; i++) octets[i] = Math.floor(Math.random() * 256);
  }
  return "c_" + Array.from(octets, (o) => o.toString(16).padStart(2, "0")).join("");
}

export function conversationVide(id: string): import("./types").Conversation {
  return {
    id,
    titre: TITRE_DEFAUT,
    messages: [],
    memoire: [],
    resume: "",
    cv: null,
  };
}

export function etatInitial(): Etat {
  const id = nouvelId();
  return { conversations: { [id]: conversationVide(id) }, active_id: id, compteur: 1 };
}

function messagesValides(valeur: unknown): ChatMessage[] {
  if (!Array.isArray(valeur)) return [];
  const messages: ChatMessage[] = [];
  for (const m of valeur) {
    if (!estObjet(m)) continue;
    const role = m.role;
    const contenu = m.content;
    if ((role === "user" || role === "assistant") && typeof contenu === "string") {
      messages.push({ role, content: contenu });
    }
  }
  return messages;
}

function cvValide(valeur: unknown): ConversationCv | null {
  if (!estObjet(valeur)) return null;
  if (typeof valeur.nom !== "string" || typeof valeur.markdown !== "string") return null;
  if (!valeur.markdown.trim()) return null;
  return { nom: valeur.nom, markdown: valeur.markdown };
}

function etatAvecConversationVide(base: Etat): Etat {
  const conversations = { ...base.conversations };
  let id = nouvelId();
  while (id in conversations) id = nouvelId();
  conversations[id] = conversationVide(id);
  return { conversations, active_id: id, compteur: base.compteur + 1 };
}

/** Valide un état (objet ou JSON) et garantit une conversation active. */
export function normaliserEtat(valeur: unknown): Etat {
  let brut: unknown = valeur;
  if (typeof brut === "string") {
    try {
      brut = brut.trim() ? JSON.parse(brut) : null;
    } catch {
      brut = null;
    }
  }
  if (!estObjet(brut)) return etatInitial();

  const conversations: Record<string, import("./types").Conversation> = {};
  const brutes = brut.conversations;
  if (estObjet(brutes)) {
    for (const [cle, c] of Object.entries(brutes)) {
      if (!estObjet(c)) continue;
      const id = typeof c.id === "string" && c.id ? c.id : cle;
      if (!id || id in conversations) continue;
      const titre = typeof c.titre === "string" && c.titre.trim() ? c.titre : TITRE_DEFAUT;
      conversations[id] = {
        id,
        titre,
        messages: messagesValides(c.messages),
        memoire: messagesValides(c.memoire),
        resume: typeof c.resume === "string" ? c.resume : "",
        cv: cvValide(c.cv),
      };
    }
  } else if (Array.isArray(brutes)) {
    for (const c of brutes) {
      if (!estObjet(c) || typeof c.id !== "string" || !c.id) continue;
      if (c.id in conversations) continue;
      const titre = typeof c.titre === "string" && c.titre.trim() ? c.titre : TITRE_DEFAUT;
      conversations[c.id] = {
        id: c.id,
        titre,
        messages: messagesValides(c.messages),
        memoire: messagesValides(c.memoire),
        resume: typeof c.resume === "string" ? c.resume : "",
        cv: cvValide(c.cv),
      };
    }
  }

  const compteurBrut = brut.compteur;
  const compteur =
    typeof compteurBrut === "number" && Number.isInteger(compteurBrut) && compteurBrut >= 0
      ? compteurBrut
      : 0;

  let activeId = typeof brut.active_id === "string" ? brut.active_id : "";
  if (!(activeId in conversations)) activeId = Object.keys(conversations)[0] ?? "";

  const etat: Etat = { conversations, active_id: activeId, compteur };
  if (Object.keys(conversations).length === 0) return etatAvecConversationVide(etat);
  return etat;
}

export function creerConversation(etat: Etat): Etat {
  return etatAvecConversationVide(etat);
}

export function estConversationVide(conv: Conversation): boolean {
  return (
    conv.messages.length === 0 &&
    conv.memoire.length === 0 &&
    !conv.resume.trim() &&
    conv.cv === null
  );
}

export function preparerNouvelleConversation(etat: Etat): Etat {
  const active = etat.conversations[etat.active_id];
  if (active && estConversationVide(active)) return etat;
  const vide = Object.values(etat.conversations).find(estConversationVide);
  if (vide) return selectionnerConversation(etat, vide.id);
  return etatAvecConversationVide(etat);
}

export function selectionnerConversation(etat: Etat, convId: string): Etat {
  if (!(convId in etat.conversations)) return etat;
  if (etat.active_id === convId) return etat;
  return { ...etat, active_id: convId };
}

export function supprimerConversation(etat: Etat, convId: string): Etat {
  const cible = convId in etat.conversations ? convId : etat.active_id;
  if (!(cible in etat.conversations)) return etat;
  const conversations = { ...etat.conversations };
  delete conversations[cible];
  if (Object.keys(conversations).length === 0) {
    return etatAvecConversationVide({ ...etat, conversations });
  }
  const activeId = etat.active_id in conversations ? etat.active_id : Object.keys(conversations)[0];
  return { ...etat, conversations, active_id: activeId };
}

export function titreDepuisTexte(texte: string): string {
  const propre = String(texte ?? "").replace(/\s+/g, " ").trim();
  if (!propre) return TITRE_DEFAUT;
  if (propre.length > LONGUEUR_TITRE) return propre.slice(0, LONGUEUR_TITRE).trimEnd() + "…";
  return propre;
}

export function ajouterMessage(etat: Etat, convId: string, role: Role, contenu: string): Etat {
  const conv = etat.conversations[convId];
  if (!conv) return etat;
  const messages = [...conv.messages, { role, content: contenu }];
  const premierUser = role === "user" && !conv.messages.some((m) => m.role === "user");
  const titre = premierUser ? titreDepuisTexte(contenu) : conv.titre;
  return {
    ...etat,
    conversations: { ...etat.conversations, [convId]: { ...conv, titre, messages } },
  };
}

export function attacherCv(etat: Etat, convId: string, cv: ConversationCv): Etat {
  const conv = etat.conversations[convId];
  if (!conv) return etat;
  return {
    ...etat,
    conversations: { ...etat.conversations, [convId]: { ...conv, cv } },
  };
}

export function retirerCv(etat: Etat, convId: string): Etat {
  const conv = etat.conversations[convId];
  if (!conv) return etat;
  return {
    ...etat,
    conversations: { ...etat.conversations, [convId]: { ...conv, cv: null } },
  };
}

/**
 * Remplace la conversation cible par la version serveur (fin.etat) tout en
 * conservant les modifications locales faites pendant le stream : active_id,
 * conversations créées/supprimées, et CV (jamais modifié par le serveur).
 * fin.etat étant construit depuis etatEnvoye, une conv supprimée localement ne
 * doit pas réapparaître.
 */
export function fusionnerConversation(local: Etat, serveur: Etat, convId: string): Etat {
  const convLocale = local.conversations[convId];
  const convServeur = serveur.conversations[convId];
  const conversations =
    convLocale && convServeur
      ? { ...local.conversations, [convId]: { ...convServeur, cv: convLocale.cv } }
      : local.conversations;
  return normaliserEtat({
    conversations,
    active_id: local.active_id,
    compteur: Math.max(local.compteur, serveur.compteur),
  });
}

export function appliquerEtape(etapes: Etape[], ev: Etape): Etape[] {
  if (ev.type === "statut") {
    const dernier = etapes[etapes.length - 1];
    if (dernier && dernier.type === "statut") {
      return [...etapes.slice(0, -1), ev];
    }
    return [...etapes, ev];
  }
  for (let i = etapes.length - 1; i >= 0; i--) {
    const e = etapes[i];
    if (e.type === "outil" && e.nom === ev.nom && e.statut === "debut") {
      const copie = [...etapes];
      copie[i] = ev;
      return copie;
    }
  }
  return [...etapes, ev];
}

export function metaVide(): Meta {
  return {
    sources: [],
    offres: [],
    outils: [],
    artefacts: [],
    fichiers: [],
    tokens_in: 0,
    tokens_out: 0,
    cout_usd: 0,
    latence_s: 0,
    modele: "",
    niveau: NIVEAU_DEFAUT,
    abstention: false,
    confirmation_demandee: false,
    erreur: "",
  };
}

function nombre(v: unknown, defaut = 0): number {
  return typeof v === "number" && Number.isFinite(v) ? v : defaut;
}

export function normaliserMeta(brut: unknown): Meta {
  const base = metaVide();
  if (!estObjet(brut)) return base;
  const sources = Array.isArray(brut.sources)
    ? brut.sources
        .filter(estObjet)
        .map((s) => ({
          id: typeof s.id === "string" ? s.id : "",
          extrait: typeof s.extrait === "string" ? s.extrait : "",
        }))
        .filter((s) => s.id.length > 0 || s.extrait.length > 0)
    : [];
  const vues = new Set<string>();
  const offres: OffreSource[] = [];
  if (Array.isArray(brut.offres)) {
    for (const o of brut.offres) {
      if (offres.length >= 50) break;
      if (!estObjet(o)) continue;
      const code = typeof o.code === "string" ? o.code.trim() : "";
      if (!code || vues.has(code)) continue;
      vues.add(code);
      const urlBrute = typeof o.url === "string" ? o.url.trim() : "";
      const url = /^https?:\/\//i.test(urlBrute) ? urlBrute : "";
      const texte = (v: unknown) => (typeof v === "string" ? v : "");
      offres.push({
        code,
        titre: texte(o.titre),
        entreprise: texte(o.entreprise),
        ville: texte(o.ville),
        contrat: texte(o.contrat),
        url,
        source: texte(o.source),
        source_label: texte(o.source_label),
        description: texte(o.description),
      });
    }
  }
  const outils = Array.isArray(brut.outils)
    ? brut.outils.filter((o): o is string => typeof o === "string")
    : [];
  const artefacts = Array.isArray(brut.artefacts)
    ? brut.artefacts.filter((a): a is string => typeof a === "string")
    : [];
  const fichiers = Array.isArray(brut.fichiers)
    ? brut.fichiers
        .filter(estObjet)
        .map((f) => ({
          chemin: typeof f.chemin === "string" ? f.chemin : "",
          nom: typeof f.nom === "string" ? f.nom : "",
          url: typeof f.url === "string" ? f.url : "",
        }))
        .filter((f) => f.url.length > 0)
    : [];
  const niveauBrut = brut.niveau;
  const niveau =
    typeof niveauBrut === "number" && [0, 1, 2, 3].includes(niveauBrut)
      ? niveauBrut
      : base.niveau;
  return {
    sources,
    offres,
    outils,
    artefacts,
    fichiers,
    tokens_in: nombre(brut.tokens_in),
    tokens_out: nombre(brut.tokens_out),
    cout_usd: nombre(brut.cout_usd),
    latence_s: nombre(brut.latence_s),
    modele: typeof brut.modele === "string" ? brut.modele : "",
    niveau,
    abstention: brut.abstention === true,
    confirmation_demandee: brut.confirmation_demandee === true,
    erreur: typeof brut.erreur === "string" ? brut.erreur : "",
  };
}

export function normaliserEtapes(brut: unknown): Etape[] {
  if (!Array.isArray(brut)) return [];
  const etapes: Etape[] = [];
  for (const e of brut) {
    if (!estObjet(e)) continue;
    if (e.type === "statut" && typeof e.texte === "string") {
      etapes.push({ type: "statut", texte: e.texte });
    } else if (e.type === "outil" && typeof e.nom === "string") {
      const statut = e.statut;
      if (statut !== "debut" && statut !== "ok" && statut !== "refus" && statut !== "erreur") continue;
      const etape: Etape = {
        type: "outil",
        nom: e.nom,
        statut,
        resume: typeof e.resume === "string" ? e.resume : "",
      };
      if (estObjet(e.arguments)) etape.arguments = e.arguments;
      etapes.push(etape);
    }
  }
  return etapes;
}

export function normaliserMetas(brut: unknown): Metas {
  if (!estObjet(brut)) return {};
  const metas: Metas = {};
  for (const [convId, valeur] of Object.entries(brut)) {
    if (!estObjet(valeur)) continue;
    const conv: MetasConv = {};
    for (const [index, m] of Object.entries(valeur)) {
      if (!/^\d+$/.test(index) || !estObjet(m)) continue;
      const meta = normaliserMeta(m);
      const stockee: MetaStockee = { ...meta };
      const etapes = normaliserEtapes(m.etapes);
      if (etapes.length > 0) stockee.etapes = etapes;
      conv[index] = stockee;
    }
    if (Object.keys(conv).length > 0) metas[convId] = conv;
  }
  return metas;
}

export function enregistrerMeta(
  metas: Metas,
  convId: string,
  index: number,
  meta: MetaStockee,
): Metas {
  const conv = { ...(metas[convId] ?? {}), [String(index)]: meta };
  return { ...metas, [convId]: conv };
}

export function supprimerMetasConv(metas: Metas, convId: string): Metas {
  if (!(convId in metas)) return metas;
  const copie = { ...metas };
  delete copie[convId];
  return copie;
}

export function normaliserNiveau(valeur: unknown): Niveau {
  return valeur === 0 || valeur === 1 || valeur === 2 || valeur === 3 ? valeur : NIVEAU_DEFAUT;
}

export function normaliserTemplateCv(valeur: unknown): TemplateCv {
  return valeur === "ats" || valeur === "moderne" || valeur === "compact"
    ? valeur
    : TEMPLATE_CV_DEFAUT;
}

export function normaliserTemplateLettre(valeur: unknown): TemplateLettre {
  return valeur === "classique" || valeur === "moderne" || valeur === "compact"
    ? valeur
    : TEMPLATE_LETTRE_DEFAUT;
}

export function normaliserEffortRaisonnement(valeur: unknown): EffortRaisonnement {
  return valeur === "low" || valeur === "medium" || valeur === "high"
    ? valeur
    : EFFORT_RAISONNEMENT_DEFAUT;
}

export function normaliserReduireAnimations(valeur: unknown): boolean {
  return valeur === true;
}

export function lireFin(data: unknown): FinData | null {
  if (!estObjet(data)) return null;
  const meta = normaliserMeta(data.meta);
  const erreur = typeof data.erreur === "string" ? data.erreur : "";
  if (erreur && !meta.erreur) meta.erreur = erreur;
  return {
    etat: data.etat ? normaliserEtat(data.etat) : null,
    conv_id: typeof data.conv_id === "string" ? data.conv_id : "",
    message: typeof data.message === "string" ? data.message : "",
    footer: typeof data.footer === "string" ? data.footer : "",
    meta,
    erreur,
  };
}

export function lireToken(data: unknown): string | null {
  if (!estObjet(data) || typeof data.texte !== "string") return null;
  return data.texte;
}

export function lireStatut(data: unknown): string | null {
  if (!estObjet(data) || typeof data.texte !== "string") return null;
  return data.texte;
}

export function lireOutil(data: unknown): EtapeOutil | null {
  if (!estObjet(data)) return null;
  const { nom, statut, resume } = data;
  if (typeof nom !== "string" || !nom) return null;
  if (statut !== "debut" && statut !== "ok" && statut !== "refus" && statut !== "erreur") {
    return null;
  }
  const outil: EtapeOutil = {
    nom,
    statut: statut as OutilStatut,
    resume: typeof resume === "string" ? resume : "",
  };
  if (estObjet(data.arguments)) outil.arguments = data.arguments;
  return outil;
}

export function lireMessageErreur(data: unknown): string {
  if (estObjet(data) && typeof data.message === "string" && data.message.trim()) {
    return data.message;
  }
  return "Une erreur inattendue est survenue.";
}

export interface Persistance {
  etat: Etat;
  metas: Metas;
  niveau: Niveau;
  theme: Theme | null;
  templateCv: TemplateCv;
  templateLettre: TemplateLettre;
  effortRaisonnement: EffortRaisonnement;
  reduireAnimations: boolean;
}

export function lireLocalStorage(): string | null {
  try {
    if (typeof localStorage === "undefined") return null;
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function chargerPersistance(raw: string | null = lireLocalStorage()): Persistance {
  const defaut = (): Persistance => ({
    etat: etatInitial(),
    metas: {},
    niveau: NIVEAU_DEFAUT,
    theme: null,
    templateCv: TEMPLATE_CV_DEFAUT,
    templateLettre: TEMPLATE_LETTRE_DEFAUT,
    effortRaisonnement: EFFORT_RAISONNEMENT_DEFAUT,
    reduireAnimations: false,
  });
  if (!raw) return defaut();
  let valeur: unknown;
  try {
    valeur = JSON.parse(raw);
  } catch {
    return defaut();
  }
  if (!estObjet(valeur)) return defaut();
  return {
    etat: normaliserEtat(valeur.etat),
    metas: normaliserMetas(valeur.metas),
    niveau: normaliserNiveau(valeur.niveau),
    theme: valeur.theme === "light" || valeur.theme === "dark" ? valeur.theme : null,
    templateCv: normaliserTemplateCv(valeur.templateCv),
    templateLettre: normaliserTemplateLettre(valeur.templateLettre),
    effortRaisonnement: normaliserEffortRaisonnement(valeur.effortRaisonnement),
    reduireAnimations: normaliserReduireAnimations(valeur.reduireAnimations),
  };
}

export function sauvegarderPersistance(p: Persistance): void {
  try {
    if (typeof localStorage === "undefined") return;
    localStorage.setItem(STORAGE_KEY, JSON.stringify(p));
  } catch {
    // quota dépassé ou stockage indisponible : on continue sans persister
  }
}

/** Construit les messages exposés au runtime assistant-ui pour la conversation active. */
export function messagesUi(
  etat: Etat,
  metas: Metas,
  live: Live | null,
  horodatage = 0,
): UiMessage[] {
  const conv = etat.conversations[etat.active_id];
  if (!conv) return [];
  const convMetas = metas[conv.id] ?? {};
  const liste: UiMessage[] = conv.messages.map((m, i) => ({
    id: `${conv.id}-m${i}`,
    role: m.role,
    content: m.content,
    streaming: false,
    etapes: [],
    extras: convMetas[String(i)] ?? null,
    erreur: "",
  }));
  if (live && live.convId === conv.id) {
    const suffixe = live.running ? "live" : `live-${horodatage}`;
    liste.push({
      id: `${conv.id}-${suffixe}`,
      role: "assistant",
      content: live.assistant,
      streaming: live.running,
      etapes: live.etapes,
      extras: null,
      erreur: live.erreur,
    });
  }
  return liste;
}

export function validerFichierCv(fichier: File): string | null {
  if (fichier.size > TAILLE_CV_MAX) return "Fichier trop volumineux (5 Mo maximum).";
  const nom = fichier.name.toLowerCase();
  if (!EXTENSIONS_CV.some((ext) => nom.endsWith(ext))) {
    return "Format non pris en charge (PDF, DOCX, TXT ou MD).";
  }
  return null;
}
