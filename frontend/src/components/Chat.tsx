import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import {
  AssistantRuntimeProvider,
  ComposerPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  useAuiState,
  useExternalStoreRuntime,
  type AppendMessage,
  type ThreadMessageLike,
} from "@assistant-ui/react";
import { cn } from "../lib/cn";
import { messagesUi } from "../lib/store";
import {
  NIVEAUX,
  type Etat,
  type Live,
  type MessageCustom,
  type Metas,
  type Niveau,
  type UiMessage,
} from "../lib/types";
import { Icon } from "./icons";
import { Markdown } from "./Markdown";
import { MetaBlock } from "./MetaBlock";
import { ErreurEncadre, ToolTimeline } from "./ToolTimeline";

interface ChatProps {
  etat: Etat;
  metas: Metas;
  live: Live | null;
  enCours: boolean;
  niveau: Niveau;
  onNiveau: (niveau: Niveau) => void;
  onEnvoyer: (question: string) => void;
  onArreter: () => void;
  composerRef: RefObject<HTMLTextAreaElement | null>;
  focusSignal: number;
}

function TexteUtilisateur({ text }: { text: string }) {
  return <span className="whitespace-pre-wrap break-words">{text}</span>;
}

function TexteAssistant({ text, status }: { text: string; status: { type: string } }) {
  const custom = useAuiState((s) => s.message?.metadata?.custom) as MessageCustom | undefined;
  const offres = custom?.extras ? (custom.extras.offres ?? undefined) : undefined;
  return <Markdown contenu={text} curseur={status.type === "running"} offres={offres} />;
}

const COMPOSANTS_UTILISATEUR = { Text: TexteUtilisateur };
const COMPOSANTS_ASSISTANT = { Text: TexteAssistant };

function MessageUtilisateur() {
  return (
    <MessagePrimitive.Root className="mb-4 flex justify-end animate-fade-in">
      <div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm leading-relaxed text-primary-foreground md:max-w-[75%]">
        <MessagePrimitive.Parts components={COMPOSANTS_UTILISATEUR} />
      </div>
    </MessagePrimitive.Root>
  );
}

function MessageAssistant() {
  const message = useAuiState((s) => s.message);
  const custom = (message.metadata?.custom ?? {}) as MessageCustom;
  const streaming = custom.streaming === true;
  const etapes = custom.etapes ?? [];
  const meta = custom.extras ?? null;
  const etapesStockees = meta?.etapes ?? [];
  const etapesAffichees = etapes.length > 0 ? etapes : etapesStockees;
  const erreurLive = custom.erreur ?? "";

  return (
    <MessagePrimitive.Root className="mb-6 animate-fade-in">
      <div className="flex gap-3">
        <div
          className="mt-0.5 hidden h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground sm:flex"
          aria-hidden="true"
        >
          <Icon nom="sparkles" className="h-3.5 w-3.5" />
        </div>
        <div className="min-w-0 flex-1">
          <ToolTimeline etapes={etapesAffichees} running={streaming} />
          {message.content.length > 0 ? (
            <MessagePrimitive.Parts components={COMPOSANTS_ASSISTANT} />
          ) : streaming ? (
            <span className="markdown-curseur" aria-hidden="true">
              ▍
            </span>
          ) : null}
          {erreurLive ? <ErreurEncadre message={erreurLive} /> : null}
          {meta ? <MetaBlock meta={meta} /> : null}
        </div>
      </div>
    </MessagePrimitive.Root>
  );
}

const COMPOSANTS_THREAD = {
  UserMessage: MessageUtilisateur,
  AssistantMessage: MessageAssistant,
};

export function Chat({
  etat,
  metas,
  live,
  enCours,
  niveau,
  onNiveau,
  onEnvoyer,
  onArreter,
  composerRef,
  focusSignal,
}: ChatProps) {
  const conversation = etat.conversations[etat.active_id];
  const liveActif = live && live.convId === etat.active_id ? live : null;
  const uiMessages = useMemo(() => messagesUi(etat, metas, live), [etat, metas, live]);
  const convId = etat.active_id;
  const aDuContenu = uiMessages.length > 0;
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const [defilement, setDefilement] = useState({ convId, defilable: false });

  // Mesure la présence d'un débordement réel pour ne montrer la flèche que si
  // le viewport est scrollable et contient des messages.
  useEffect(() => {
    const el = viewportRef.current;
    if (!el) {
      setDefilement((prev) =>
        prev.convId === convId && !prev.defilable ? prev : { convId, defilable: false },
      );
      return undefined;
    }
    const mesurer = () => {
      const actif = aDuContenu && el.scrollHeight > el.clientHeight;
      setDefilement((prev) =>
        prev.convId === convId && prev.defilable === actif ? prev : { convId, defilable: actif },
      );
    };
    mesurer();
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(mesurer);
      ro.observe(el);
      const contenu = el.firstElementChild;
      if (contenu) ro.observe(contenu);
    }
    let mo: MutationObserver | null = null;
    if (typeof MutationObserver !== "undefined") {
      mo = new MutationObserver(mesurer);
      mo.observe(el, { childList: true, subtree: true, characterData: true });
    }
    window.addEventListener("resize", mesurer);
    return () => {
      ro?.disconnect();
      mo?.disconnect();
      window.removeEventListener("resize", mesurer);
    };
  }, [convId, aDuContenu]);

  const convertMessage = useCallback((m: UiMessage): ThreadMessageLike => {
    const custom: MessageCustom = {
      streaming: m.streaming,
      etapes: m.etapes,
      extras: m.extras,
      erreur: m.erreur,
    };
    const base: ThreadMessageLike = {
      id: m.id,
      role: m.role,
      content: m.content,
      metadata: { custom: custom as unknown as Record<string, unknown> },
    };
    if (m.role === "assistant") {
      return {
        ...base,
        status: m.streaming
          ? { type: "running" }
          : { type: "complete", reason: "stop" },
      };
    }
    return base;
  }, []);

  const runtime = useExternalStoreRuntime<UiMessage>({
    messages: uiMessages,
    isRunning: liveActif?.running === true,
    isSendDisabled: enCours && liveActif?.running !== true,
    convertMessage,
    onNew: async (message: AppendMessage) => {
      const texte = message.content
        .filter((p): p is Extract<(typeof message.content)[number], { type: "text" }> => p.type === "text")
        .map((p) => p.text)
        .join("");
      if (texte.trim()) onEnvoyer(texte);
    },
    onCancel: async () => {
      onArreter();
    },
  });

  useEffect(() => {
    if (focusSignal > 0) composerRef.current?.focus();
  }, [focusSignal, composerRef]);

  // État dérivé du live : useAuiState exige d'être sous AssistantRuntimeProvider.
  const running = liveActif?.running === true;
  const cvActif = conversation?.cv ?? null;

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root className="flex h-full min-h-0 flex-1 flex-col bg-background">
        <div className="relative flex min-h-0 flex-1 flex-col">
          <ThreadPrimitive.Viewport ref={viewportRef} className="min-h-0 flex-1 overflow-y-auto">
            <div className="mx-auto w-full max-w-3xl px-4 py-6 md:px-6">
              <ThreadPrimitive.Empty>
                <div className="flex min-h-[50vh] flex-col items-center justify-center text-center">
                  <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-muted text-muted-foreground">
                    <Icon nom="sparkles" className="h-5 w-5" />
                  </div>
                  <h2 className="text-xl font-semibold tracking-tight">
                    Comment puis-je vous aider ?
                  </h2>
                  <p className="mt-2 max-w-md text-sm text-muted-foreground">
                    Posez une question, par exemple : « trouve-moi des offres de data à Paris »
                  </p>
                  <p className="mt-1 max-w-md text-xs text-muted-foreground/80">
                    L'assistant peut rechercher des offres et rédiger des lettres.
                  </p>
                </div>
              </ThreadPrimitive.Empty>
              <ThreadPrimitive.Messages components={COMPOSANTS_THREAD} />
            </div>
          </ThreadPrimitive.Viewport>
          {aDuContenu && defilement.convId === convId && defilement.defilable ? (
            <ThreadPrimitive.ScrollToBottom
              behavior="smooth"
              aria-label="Descendre en bas"
              className="absolute bottom-4 left-1/2 flex h-8 w-8 -translate-x-1/2 items-center justify-center rounded-full border border-border bg-background text-muted-foreground shadow-md transition-colors hover:text-foreground disabled:hidden"
            >
              <Icon nom="chevron" className="h-4 w-4" />
            </ThreadPrimitive.ScrollToBottom>
          ) : null}
        </div>

        <div className="border-t border-border bg-background px-4 pb-3 pt-3 md:px-6">
          <div className="mx-auto w-full max-w-3xl space-y-2.5">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
              <div
                role="group"
                aria-label="Niveau de raisonnement"
                className="flex flex-wrap items-center gap-1.5"
              >
                <span className="text-muted-foreground">Niveau :</span>
                <div className="inline-flex rounded-lg border border-border bg-muted/50 p-0.5">
                  {NIVEAUX.map((n) => (
                    <button
                      key={n.valeur}
                      type="button"
                      aria-pressed={niveau === n.valeur}
                      aria-label={n.libelle}
                      title={n.libelle}
                      onClick={() => onNiveau(n.valeur)}
                      className={cn(
                        "rounded-md px-2 py-1 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        niveau === n.valeur
                          ? "bg-background text-foreground shadow-sm"
                          : "text-muted-foreground hover:text-foreground",
                      )}
                    >
                      N{n.valeur}
                    </button>
                  ))}
                </div>
                <span className="hidden text-muted-foreground sm:inline">
                  {NIVEAUX.find((n) => n.valeur === niveau)?.libelle ?? ""}
                </span>
              </div>

              <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                <Icon nom="file" className="h-3.5 w-3.5" />
                {cvActif ? (
                  <>
                    CV actif : <span className="font-medium text-foreground/80">{cvActif.nom}</span>
                  </>
                ) : (
                  "CV actif : CV du projet"
                )}
              </span>
            </div>

            <ComposerPrimitive.Root className="relative rounded-2xl border border-input bg-background shadow-sm transition-colors focus-within:ring-2 focus-within:ring-ring">
              <ComposerPrimitive.Input
                ref={composerRef}
                submitMode="enter"
                rows={1}
                minRows={1}
                maxRows={8}
                placeholder="Posez une question, par exemple : trouve-moi des offres de data à Paris"
                aria-label="Votre message"
                className="block max-h-48 w-full resize-none bg-transparent px-4 py-3 pr-14 text-sm leading-relaxed placeholder:text-muted-foreground focus:outline-none focus-visible:outline-none"
              />
              <div className="absolute bottom-2 right-2 flex items-center gap-1">
                {running ? (
                  <ComposerPrimitive.Cancel
                    aria-label="Arrêter la génération"
                    title="Arrêter la génération"
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <Icon nom="stop" className="h-3.5 w-3.5" />
                  </ComposerPrimitive.Cancel>
                ) : (
                  <ComposerPrimitive.Send
                    aria-label="Envoyer le message"
                    title="Envoyer (Entrée)"
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-40"
                  >
                    <Icon nom="send" className="h-3.5 w-3.5" />
                  </ComposerPrimitive.Send>
                )}
              </div>
            </ComposerPrimitive.Root>
            <p className="text-center text-[11px] text-muted-foreground">
              Entrée pour envoyer · Maj+Entrée pour un saut de ligne
              {enCours && liveActif?.running !== true
                ? " · génération en cours dans une autre conversation"
                : ""}
            </p>
          </div>
        </div>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
