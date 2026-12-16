import { SSEParser, parseEvenement, type SSEEvent } from "./sse";
import type { Conversation, ConversationServeur, Etat, MetasConv, Niveau } from "./types";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export const MESSAGE_RESEAU =
  "Impossible de joindre le serveur. Vérifiez votre connexion et réessayez.";
export const MESSAGE_SESSION = "Votre session a expiré. Veuillez vous reconnecter.";

function estAbandon(e: unknown): boolean {
  return (
    (typeof DOMException !== "undefined" && e instanceof DOMException && e.name === "AbortError") ||
    (e instanceof Error && e.name === "AbortError")
  );
}

async function lireDetail(res: Response, fallback: string): Promise<string> {
  try {
    const corps = await res.json();
    if (corps && typeof corps.detail === "string" && corps.detail.trim()) return corps.detail;
  } catch {
    // corps non JSON
  }
  return fallback;
}

async function requete<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, { credentials: "same-origin", ...init });
  } catch (e) {
    if (estAbandon(e)) throw e;
    throw new ApiError(0, MESSAGE_RESEAU);
  }
  if (!res.ok) {
    const fallback =
      res.status === 401
        ? "Authentification requise"
        : `Erreur du serveur (${res.status})`;
    throw new ApiError(res.status, await lireDetail(res, fallback));
  }
  const texte = await res.text();
  if (!texte.trim()) return undefined as T;
  try {
    return JSON.parse(texte) as T;
  } catch {
    throw new ApiError(res.status, "Réponse du serveur illisible.");
  }
}

export interface MeResponse {
  auth_required: boolean;
  authenticated: boolean;
  user: string | null;
}

export function getMe(): Promise<MeResponse> {
  return requete<MeResponse>("/api/me");
}

export function login(
  username: string,
  password: string,
): Promise<{ authenticated: boolean; user: string }> {
  return requete<{ authenticated: boolean; user: string }>("/api/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
}

export async function logout(): Promise<void> {
  try {
    await fetch("/api/logout", {
      method: "POST",
      credentials: "same-origin",
    });
  } catch {
    // déconnexion locale même si le serveur est injoignable
  }
}

export function extraireCv(fichier: File): Promise<{ nom: string; markdown: string }> {
  const form = new FormData();
  form.append("file", fichier);
  return requete<{ nom: string; markdown: string }>("/api/cv/extract", {
    method: "POST",
    body: form,
  });
}

export function resetSuivi(): Promise<{ ok: boolean }> {
  return requete<{ ok: boolean }>("/api/suivi/reset", { method: "POST" });
}

export interface ReponseConversations {
  backend: "turso" | "local";
  persistant: boolean;
  conversations: ConversationServeur[];
}

export function listerConversations(): Promise<ReponseConversations> {
  return requete<ReponseConversations>("/api/conversations");
}

export function enregistrerConversation(
  id: string,
  conversation: Conversation,
  metas: MetasConv,
): Promise<{ ok: boolean; id: string; updated_at: number }> {
  return requete<{ ok: boolean; id: string; updated_at: number }>(
    `/api/conversations/${encodeURIComponent(id)}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conversation, metas }),
    },
  );
}

export function supprimerConversationServeur(id: string): Promise<{ ok: boolean }> {
  return requete<{ ok: boolean }>(`/api/conversations/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

export interface ChatRequest {
  etat: Etat;
  question: string;
  niveau: Niveau;
  autoriser_excel: boolean;
}

export async function streamChat(
  requeteChat: ChatRequest,
  onEvent: (ev: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch("/api/chat", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(requeteChat),
      signal,
    });
  } catch (e) {
    if (estAbandon(e)) throw e;
    throw new ApiError(0, MESSAGE_RESEAU);
  }
  if (!res.ok) {
    const fallback =
      res.status === 401
        ? "Authentification requise"
        : `Erreur du serveur (${res.status})`;
    throw new ApiError(res.status, await lireDetail(res, fallback));
  }
  if (!res.body) throw new ApiError(res.status, "Réponse du serveur vide.");

  const reader = res.body.getReader();
  const parser = new SSEParser();
  const traiter = (raw: ReturnType<SSEParser["push"]>[number]) => {
    const ev = parseEvenement(raw);
    if (ev) onEvent(ev);
  };
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      if (value) for (const raw of parser.push(value)) traiter(raw);
    }
    for (const raw of parser.finish()) traiter(raw);
  } finally {
    try {
      reader.releaseLock();
    } catch {
      // déjà libéré
    }
  }
}

export { estAbandon };
