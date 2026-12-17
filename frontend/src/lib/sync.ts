import { normaliserEtat, normaliserMetas } from "./store";
import type { Conversation, ConversationServeur, Etat, Metas, MetasConv } from "./types";

export function estConversationUtile(conv: Conversation | null | undefined): boolean {
  if (!conv) return false;
  const messageUtile =
    Array.isArray(conv.messages) &&
    conv.messages.some((m) => typeof m?.content === "string" && m.content.trim().length > 0);
  const cvUtile =
    conv.cv !== null &&
    typeof conv.cv === "object" &&
    typeof conv.cv.markdown === "string" &&
    conv.cv.markdown.trim().length > 0;
  return messageUtile || cvUtile;
}

export function conversationsEnvoyables(etat: Etat): Conversation[] {
  return Object.values(etat.conversations).filter(estConversationUtile);
}

export interface PayloadSync {
  conversation: Conversation;
  metas: MetasConv;
}

export function clePayloadSync(conversation: Conversation, metas: MetasConv): string {
  return JSON.stringify({ conversation, metas });
}

export interface OperationPut {
  id: string;
  cle: string;
  payload: PayloadSync;
}

export interface DiffSync {
  puts: OperationPut[];
  suppressions: string[];
}

export function calculerDiffSync(
  etat: Etat,
  metas: Metas,
  derniers: Record<string, string>,
): DiffSync {
  const puts: OperationPut[] = [];
  for (const conv of Object.values(etat.conversations)) {
    if (!estConversationUtile(conv)) continue;
    const metasConv = metas[conv.id] ?? {};
    const cle = clePayloadSync(conv, metasConv);
    if (derniers[conv.id] === cle) continue;
    puts.push({ id: conv.id, cle, payload: { conversation: conv, metas: metasConv } });
  }
  const suppressions: string[] = [];
  for (const id of Object.keys(derniers)) {
    if (!(id in etat.conversations)) suppressions.push(id);
  }
  return { puts, suppressions };
}

export interface EtatServeur {
  etat: Etat;
  metas: Metas;
  derniers: Record<string, string>;
  change: boolean;
}

function canonEtat(etat: Etat, metas: Metas): string {
  const ids = Object.keys(etat.conversations).sort();
  return JSON.stringify({
    active_id: etat.active_id,
    conversations: ids.map((id) => etat.conversations[id]),
    metas: ids.map((id) => metas[id] ?? {}),
  });
}

export interface OptionsDepuisServeur {
  conserverActiveVide?: boolean;
}

/**
 * Construit l'état local à partir des conversations du serveur partagé.
 * Renvoie null si aucun record exploitable.
 */
export function depuisServeur(
  local: Etat,
  metasLocal: Metas,
  records: ConversationServeur[],
  options: OptionsDepuisServeur = {},
): EtatServeur | null {
  if (!Array.isArray(records) || records.length === 0) return null;
  const conversations: Record<string, Conversation> = {};
  const metas: Metas = {};
  const derniers: Record<string, string> = {};
  for (const r of records) {
    if (!r || typeof r.id !== "string" || !r.id) continue;
    if (typeof r.conversation !== "object" || r.conversation === null) continue;
    const id = r.id;
    if (id in conversations) continue;
    const convBrute = r.conversation as unknown as Record<string, unknown>;
    const titre =
      typeof convBrute.titre === "string" && convBrute.titre.trim()
        ? convBrute.titre
        : typeof r.titre === "string"
          ? r.titre
          : "";
    const etatUn = normaliserEtat({
      conversations: { [id]: { ...convBrute, id, titre } },
      active_id: id,
      compteur: 0,
    });
    const conversation = etatUn.conversations[id];
    if (!conversation) continue;
    conversations[id] = conversation;
    const convMetas = normaliserMetas({ [id]: r.metas })[id] ?? {};
    if (Object.keys(convMetas).length > 0) metas[id] = convMetas;
    derniers[id] = clePayloadSync(conversation, convMetas);
  }
  const ids = Object.keys(conversations);
  if (ids.length === 0) return null;
  if (options.conserverActiveVide === true) {
    const activeLocal = local.active_id ? local.conversations[local.active_id] : undefined;
    if (activeLocal && !(local.active_id in conversations) && !estConversationUtile(activeLocal)) {
      conversations[local.active_id] = activeLocal;
      const metasActive = metasLocal[local.active_id];
      if (metasActive && Object.keys(metasActive).length > 0) {
        metas[local.active_id] = metasActive;
      }
      ids.push(local.active_id);
    }
  }
  const activeId = local.active_id && local.active_id in conversations ? local.active_id : ids[0];
  const etat: Etat = {
    conversations,
    active_id: activeId,
    compteur: Math.max(local.compteur, ids.length),
  };
  const change = canonEtat(local, metasLocal) !== canonEtat(etat, metas);
  return { etat, metas, derniers, change };
}
