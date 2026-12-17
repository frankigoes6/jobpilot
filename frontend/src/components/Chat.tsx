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
  TEMPLATES_CV,
  TEMPLATES_LETTRE,
  type Etat,
  type Live,
  type MessageCustom,
  type Metas,
  type Niveau,
  type TemplateCv,
  type TemplateLettre,
  type UiMessage,
} from "../lib/types";
import { Icon } from "./icons";
import { Logo } from "./Logo";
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
  templateCv: TemplateCv;
  onTemplateCv: (template: TemplateCv) => void;
  templateLettre: TemplateLettre;
  onTemplateLettre: (template: TemplateLettre) => void;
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

const COULEURS_NIVEAU: Record<string, string> = {
  "0": "border-encre bg-rouge text-white",
  "1": "border-encre bg-jaune text-encre",
  "2": "border-encre bg-bleu text-white",
  "3": "border-encre bg-vert text-encre",
};

function MessageUtilisateur() {
  return (
    <MessagePrimitive.Root className="mb-4 flex justify-end animate-fade-in">
      <div className="max-w-[85%] rounded-[6px] rounded-br-[2px] border-2 border-encre bg-jaune px-4 py-2.5 text-sm leading-relaxed text-encre shadow-[2px_2px_0_var(--hard-shadow)] md:max-w-[75%]">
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

  const aDuCorps = message.content.length > 0 || streaming || Boolean(erreurLive);

  return (
    <MessagePrimitive.Root className="mb-6 animate-fade-in">
      <div className="flex gap-3">
        <div
          className="mt-0.5 hidden h-8 w-8 shrink-0 -rotate-6 items-center justify-center rounded-full border-2 border-encre bg-bleu text-white shadow-[2px_2px_0_var(--hard-shadow)] sm:flex"
          aria-hidden="true"
        >
          <Icon nom="sparkles" className="h-3.5 w-3.5" />
        </div>
        <div className="min-w-0 flex-1">
          <ToolTimeline etapes={etapesAffichees} running={streaming} />
          {aDuCorps ? (
            <div className="rounded-[8px] border-y-2 border-r-2 border-l-[6px] border-line border-l-bleu bg-card px-4 py-3 text-sm text-card-foreground shadow-hard-sm">
              {message.content.length > 0 ? (
                <MessagePrimitive.Parts components={COMPOSANTS_ASSISTANT} />
              ) : streaming ? (
                <span className="markdown-curseur" aria-hidden="true">
                  ▍
                </span>
              ) : null}
              {erreurLive ? <ErreurEncadre message={erreurLive} /> : null}
            </div>
          ) : null}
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
  templateCv,
  onTemplateCv,
  templateLettre,
  onTemplateLettre,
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
                  <div className="relative w-full max-w-lg overflow-hidden rounded-[8px] border-2 border-line bg-card px-5 pb-10 pt-8 shadow-hard">
                    <div className="airmail absolute inset-x-0 top-0 h-2.5" aria-hidden="true" />
                    <div
                      className="soleil-trame absolute -right-10 -top-6 h-36 w-36 rounded-full opacity-80"
                      aria-hidden="true"
                    />
                    <div
                      className="pointer-events-none absolute inset-x-0 bottom-3 select-none text-center font-mono text-[9px] font-bold tracking-[0.25em] text-muted-foreground/60"
                      aria-hidden="true"
                    >
                      ✈ · · · · · · · · · · · · ·
                    </div>
                    <div className="relative flex justify-center">
                      <div className="flex h-12 w-12 -rotate-6 items-center justify-center rounded-full border-2 border-encre bg-bleu text-white shadow-[3px_3px_0_var(--hard-shadow)]">
                        <Logo className="h-6 w-6" />
                      </div>
                    </div>
                    <span className="relative mt-3 inline-block rounded-[3px] border border-encre bg-jaune px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wide text-encre">
                      VOL. JP-040
                    </span>
                    <h2 className="relative mt-2 text-balance font-display text-xl font-extrabold tracking-tight sm:text-2xl">
                      Comment puis-je vous aider ?
                    </h2>
                    <p className="relative mx-auto mt-3 max-w-sm rounded-[4px] border-2 border-dashed border-encre/40 bg-background px-3 py-2 font-mono text-[11px] text-muted-foreground dark:border-papier/40 sm:text-xs">
                      Posez une question, par exemple : « trouve-moi des offres de data à Paris »
                    </p>
                    <p className="relative mt-2 max-w-md text-xs text-muted-foreground sm:mx-auto">
                      L'assistant peut rechercher des offres et rédiger des lettres.
                    </p>
                  </div>
                </div>
              </ThreadPrimitive.Empty>
              <ThreadPrimitive.Messages components={COMPOSANTS_THREAD} />
            </div>
          </ThreadPrimitive.Viewport>
          {aDuContenu && defilement.convId === convId && defilement.defilable ? (
            <ThreadPrimitive.ScrollToBottom
              behavior="smooth"
              aria-label="Descendre en bas"
              className="absolute bottom-4 left-1/2 flex h-9 w-9 -translate-x-1/2 items-center justify-center rounded-full border-2 border-encre bg-jaune text-encre shadow-[2px_2px_0_var(--hard-shadow)] transition-colors hover:bg-papier focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bleu focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:hidden"
            >
              <Icon nom="chevron" className="h-4 w-4" />
            </ThreadPrimitive.ScrollToBottom>
          ) : null}
        </div>

        <div className="border-t-2 border-line bg-card px-4 pb-3 pt-3 md:px-6">
          <div className="mx-auto w-full max-w-3xl space-y-2.5">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 font-mono text-[11px]">
              <div
                role="group"
                aria-label="Niveau de raisonnement"
                className="flex flex-wrap items-center gap-1.5"
              >
                <span className="font-bold uppercase tracking-wide text-muted-foreground">
                  Niveau :
                </span>
                <div className="inline-flex items-center gap-1 rounded-[6px] border-2 border-line bg-background p-1">
                  {NIVEAUX.map((n) => (
                    <button
                      key={n.valeur}
                      type="button"
                      aria-pressed={niveau === n.valeur}
                      aria-label={n.libelle}
                      title={n.libelle}
                      onClick={() => onNiveau(n.valeur)}
                      className={cn(
                        "rounded-[3px] border-2 px-2 py-0.5 font-bold leading-5 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card",
                        niveau === n.valeur
                          ? cn(COULEURS_NIVEAU[String(n.valeur)], "shadow-[1.5px_1.5px_0_var(--hard-shadow)]")
                          : "border-transparent text-muted-foreground hover:border-encre/40 hover:bg-card hover:text-foreground dark:hover:border-papier/40",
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

              <label className="inline-flex items-center gap-1.5 text-muted-foreground">
                <span className="font-bold uppercase tracking-wide">CV :</span>
                <select
                  aria-label="Template de CV"
                  value={templateCv}
                  onChange={(e) => onTemplateCv(e.target.value as TemplateCv)}
                  className="rounded-[4px] border-2 border-line bg-background px-1.5 py-0.5 font-mono text-[11px] font-bold text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card"
                >
                  {TEMPLATES_CV.map((t) => (
                    <option key={t.valeur} value={t.valeur}>
                      {t.libelle}
                    </option>
                  ))}
                </select>
              </label>

              <label className="inline-flex items-center gap-1.5 text-muted-foreground">
                <span className="font-bold uppercase tracking-wide">Lettre :</span>
                <select
                  aria-label="Template de lettre"
                  value={templateLettre}
                  onChange={(e) => onTemplateLettre(e.target.value as TemplateLettre)}
                  className="rounded-[4px] border-2 border-line bg-background px-1.5 py-0.5 font-mono text-[11px] font-bold text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card"
                >
                  {TEMPLATES_LETTRE.map((t) => (
                    <option key={t.valeur} value={t.valeur}>
                      {t.libelle}
                    </option>
                  ))}
                </select>
              </label>

              <span className="inline-flex min-w-0 items-center gap-1.5 text-muted-foreground">
                <Icon nom="file" className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">
                  {cvActif ? (
                    <>
                      CV actif : <span className="font-bold text-foreground/85">{cvActif.nom}</span>
                    </>
                  ) : (
                    "CV actif : CV du projet"
                  )}
                </span>
              </span>
            </div>

            <ComposerPrimitive.Root className="relative rounded-[8px] border-2 border-line bg-background shadow-hard transition-colors focus-within:border-bleu focus-within:ring-2 focus-within:ring-bleu/40 dark:focus-within:border-jaune dark:focus-within:ring-jaune/40">
              <ComposerPrimitive.Input
                ref={composerRef}
                submitMode="enter"
                rows={1}
                minRows={1}
                maxRows={8}
                placeholder="Posez une question, par exemple : trouve-moi des offres de data à Paris"
                aria-label="Votre message"
                className="block max-h-48 w-full resize-none bg-transparent px-4 py-3 pr-16 text-sm leading-relaxed placeholder:text-muted-foreground focus:outline-none focus-visible:outline-none"
              />
              <div className="absolute bottom-2 right-2 flex items-center gap-1">
                {running ? (
                  <ComposerPrimitive.Cancel
                    aria-label="Arrêter la génération"
                    title="Arrêter la génération"
                    className="inline-flex h-9 w-9 items-center justify-center rounded-[5px] border-2 border-encre bg-rouge text-white shadow-[2px_2px_0_var(--hard-shadow)] transition-all active:translate-x-[1px] active:translate-y-[1px] active:shadow-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bleu focus-visible:ring-offset-2 focus-visible:ring-offset-card"
                  >
                    <Icon nom="stop" className="h-3.5 w-3.5" />
                  </ComposerPrimitive.Cancel>
                ) : (
                  <ComposerPrimitive.Send
                    aria-label="Envoyer le message"
                    title="Envoyer (Entrée)"
                    className="inline-flex h-9 w-9 items-center justify-center rounded-[5px] border-2 border-encre bg-bleu text-white shadow-[2px_2px_0_var(--hard-shadow)] transition-all hover:brightness-105 active:translate-x-[1px] active:translate-y-[1px] active:shadow-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bleu focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:pointer-events-none disabled:opacity-40 disabled:shadow-none"
                  >
                    <Icon nom="send" className="h-3.5 w-3.5" />
                  </ComposerPrimitive.Send>
                )}
              </div>
            </ComposerPrimitive.Root>
            <p className="text-center font-mono text-[10px] text-muted-foreground">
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
