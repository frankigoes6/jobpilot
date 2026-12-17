export type Role = "user" | "assistant";

export interface ChatMessage {
  role: Role;
  content: string;
}

export interface ConversationCv {
  nom: string;
  markdown: string;
}

export interface Conversation {
  id: string;
  titre: string;
  messages: ChatMessage[];
  memoire: ChatMessage[];
  resume: string;
  cv: ConversationCv | null;
}

export interface Etat {
  conversations: Record<string, Conversation>;
  active_id: string;
  compteur: number;
}

export interface ConversationServeur {
  id: string;
  titre: string;
  updated_at: number;
  conversation: Conversation;
  metas: MetasConv;
}

export type Niveau = 0 | 1 | 2 | 3;

export const NIVEAUX: { valeur: Niveau; libelle: string; description: string }[] = [
  { valeur: 0, libelle: "N0 : LLM seul", description: "Réponse directe, sans outil." },
  { valeur: 1, libelle: "N1 : RAG", description: "Recherche dans vos documents indexés." },
  { valeur: 2, libelle: "N2 : Agent outils", description: "Recherche d'offres et rédaction des documents." },
  { valeur: 3, libelle: "N3 : Agent + critique", description: "Ajoute une critique avant la réponse finale." },
];

export type EffortRaisonnement = "low" | "medium" | "high";

export const EFFORTS_RAISONNEMENT: {
  valeur: EffortRaisonnement;
  libelle: string;
  description: string;
}[] = [
  { valeur: "low", libelle: "Faible", description: "Rapide et économe." },
  { valeur: "medium", libelle: "Moyen", description: "Équilibre entre vitesse et profondeur." },
  { valeur: "high", libelle: "Élevé", description: "Plus lent et plus coûteux, réponse plus approfondie." },
];

export type TemplateCv = "ats" | "moderne" | "compact";
export type TemplateLettre = "classique" | "moderne" | "compact";

export const TEMPLATES_CV: { valeur: TemplateCv; libelle: string }[] = [
  { valeur: "ats", libelle: "ATS" },
  { valeur: "moderne", libelle: "Moderne" },
  { valeur: "compact", libelle: "Compact" },
];

export const TEMPLATES_LETTRE: { valeur: TemplateLettre; libelle: string }[] = [
  { valeur: "classique", libelle: "Classique" },
  { valeur: "moderne", libelle: "Moderne" },
  { valeur: "compact", libelle: "Compact" },
];

export interface SourceItem {
  id: string;
  extrait: string;
}

export interface FichierArtefact {
  chemin: string;
  nom: string;
  url: string;
}

export interface OffreSource {
  code: string;
  titre: string;
  entreprise: string;
  ville: string;
  contrat: string;
  url: string;
  source: string;
  source_label: string;
  description: string;
}

export interface Meta {
  sources: SourceItem[];
  offres: OffreSource[];
  outils: string[];
  artefacts: string[];
  fichiers: FichierArtefact[];
  tokens_in: number;
  tokens_out: number;
  cout_usd: number;
  latence_s: number;
  modele: string;
  niveau: number;
  abstention: boolean;
  confirmation_demandee: boolean;
  erreur: string;
}

export interface MetaStockee extends Meta {
  etapes?: Etape[];
}

/** Index de message (en chaîne) -> métadonnées du tour assistant. */
export type MetasConv = Record<string, MetaStockee>;
export type Metas = Record<string, MetasConv>;

export type OutilStatut = "debut" | "ok" | "refus" | "erreur";

export interface EtapeOutil {
  nom: string;
  statut: OutilStatut;
  resume: string;
  arguments?: Record<string, unknown>;
}

export type Etape =
  | { type: "statut"; texte: string }
  | ({ type: "outil" } & EtapeOutil);

export interface FinData {
  etat: Etat | null;
  conv_id: string;
  message: string;
  footer: string;
  meta: Meta;
  erreur: string;
}

export interface Live {
  convId: string;
  assistant: string;
  etapes: Etape[];
  erreur: string;
  running: boolean;
}

/** Message tel que consommé par le runtime assistant-ui. */
export interface UiMessage {
  id: string;
  role: Role;
  content: string;
  streaming: boolean;
  etapes: Etape[];
  extras: MetaStockee | null;
  erreur: string;
}

export interface MessageCustom {
  streaming?: boolean;
  etapes?: Etape[];
  extras?: MetaStockee | null;
  erreur?: string;
}

export type Theme = "light" | "dark";
