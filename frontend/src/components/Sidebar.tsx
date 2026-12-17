import { useRef, useState, type DragEvent } from "react";
import { ApiError, extraireCv } from "../lib/api";
import { cn } from "../lib/cn";
import { extraitApercu } from "../lib/format";
import { validerFichierCv } from "../lib/store";
import type { ConversationCv, Etat } from "../lib/types";
import { Icon } from "./icons";
import { Logo } from "./Logo";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";

interface SidebarProps {
  etat: Etat;
  ouvertMobile: boolean;
  onFermerMobile: () => void;
  onNouvelle: () => void;
  onSelectionner: (id: string) => void;
  onSupprimer: (id: string) => void;
  onAttacherCv: (cv: ConversationCv) => void;
  onRetirerCv: () => void;
  onSessionExpiree: () => void;
  authRequired: boolean;
  utilisateur: string | null;
  onDeconnexion: () => void;
  repliee: boolean;
  onToggleRepliee: () => void;
  syncServeur: boolean;
  onOuvrirParametres: () => void;
}

export function Sidebar({
  etat,
  ouvertMobile,
  onFermerMobile,
  onNouvelle,
  onSelectionner,
  onSupprimer,
  onAttacherCv,
  onRetirerCv,
  onSessionExpiree,
  authRequired,
  utilisateur,
  onDeconnexion,
  repliee,
  onToggleRepliee,
  syncServeur,
  onOuvrirParametres,
}: SidebarProps) {
  const [survolCv, setSurvolCv] = useState(false);
  const [chargementCv, setChargementCv] = useState(false);
  const [erreurCv, setErreurCv] = useState<string | null>(null);
  const inputCvRef = useRef<HTMLInputElement>(null);

  const conversations = Object.values(etat.conversations);
  const active = etat.conversations[etat.active_id];
  const cv = active?.cv ?? null;

  async function traiterFichierCv(fichier: File) {
    const erreurValidation = validerFichierCv(fichier);
    if (erreurValidation) {
      setErreurCv(erreurValidation);
      return;
    }
    setErreurCv(null);
    setChargementCv(true);
    try {
      const resultat = await extraireCv(fichier);
      if (!resultat || !resultat.markdown || !resultat.markdown.trim()) {
        setErreurCv("Aucun texte exploitable n'a été trouvé dans ce fichier.");
        return;
      }
      onAttacherCv({ nom: resultat.nom || fichier.name, markdown: resultat.markdown });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onSessionExpiree();
        return;
      }
      setErreurCv(
        err instanceof ApiError ? err.detail : "L'import du CV a échoué. Réessayez.",
      );
    } finally {
      setChargementCv(false);
    }
  }

  function surDropCv(e: DragEvent<HTMLElement>) {
    e.preventDefault();
    setSurvolCv(false);
    const fichier = e.dataTransfer.files?.[0];
    if (fichier && !chargementCv) void traiterFichierCv(fichier);
  }

  function surDragOverCv(e: DragEvent<HTMLElement>) {
    e.preventDefault();
    if (!chargementCv) setSurvolCv(true);
  }

  return (
    <>
      {ouvertMobile ? (
        <div
          className="fixed inset-0 z-30 bg-black/40 md:hidden"
          onClick={onFermerMobile}
          aria-hidden="true"
        />
      ) : null}
      <aside
        id="jobpilot-sidebar"
        aria-label="Barre latérale"
        inert={repliee && !ouvertMobile ? true : undefined}
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-[300px] max-w-[85vw] flex-col border-r-2 border-line bg-card transition-all duration-200 md:static md:z-auto md:max-w-none md:shrink-0 md:translate-x-0 md:overflow-hidden md:shadow-none",
          repliee ? "md:w-0 md:invisible md:opacity-0" : "md:w-[280px] md:opacity-100",
          ouvertMobile ? "translate-x-0 shadow-hard-lg" : "-translate-x-full max-md:invisible",
        )}
      >
        <div className="flex min-h-0 min-w-[280px] flex-1 flex-col">
        <div className="airmail shrink-0" aria-hidden="true" />
        <div className="flex items-center justify-between gap-2 px-4 pb-2 pt-3">
          <div className="flex min-w-0 items-center gap-2">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[5px] border-2 border-line bg-bleu text-white shadow-hard-sm">
              <Logo className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <span className="block font-display text-base font-extrabold uppercase leading-none tracking-tight">
                JobPilot
              </span>
              <span className="mt-1 inline-block rounded-[2px] border border-encre bg-jaune px-1 font-mono text-[8.5px] font-bold leading-[13px] tracking-wide text-encre">
                VOL. JP-040
              </span>
            </div>
          </div>
          <div className="flex items-center gap-1">
            <Button
              variant="ghost"
              size="icon-sm"
              className="hidden md:inline-flex"
              onClick={onToggleRepliee}
              aria-label="Replier la barre latérale"
              title="Replier la barre latérale"
              aria-expanded={!repliee}
              aria-controls="jobpilot-sidebar"
            >
              <Icon nom="sidebar" />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              className="md:hidden"
              onClick={onFermerMobile}
              aria-label="Fermer le menu"
            >
              <Icon nom="x" />
            </Button>
          </div>
        </div>

        <div className="px-4 pb-3 pt-1">
          <Button
            variant="secondary"
            className="h-10 w-full justify-start shadow-[3px_3px_0_#1D4ED8]"
            onClick={onNouvelle}
          >
            <Icon nom="plus" />
            Nouvelle conversation
          </Button>
        </div>

        <nav aria-label="Conversations" className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
          <ul className="space-y-1.5">
            {conversations.map((conv) => {
              const estActive = conv.id === etat.active_id;
              const dernier = conv.messages[conv.messages.length - 1];
              const apercu = dernier ? extraitApercu(dernier.content) : "";
              return (
                <li
                  key={conv.id}
                  className={cn(
                    "group flex items-center gap-1 rounded-[5px] border-2 pr-1 transition-colors",
                    estActive
                      ? "border-line bg-jaune text-encre shadow-hard-sm"
                      : "border-transparent text-card-foreground hover:border-encre/30 hover:bg-background dark:hover:border-papier/30",
                  )}
                >
                  <button
                    type="button"
                    onClick={() => onSelectionner(conv.id)}
                    aria-current={estActive ? "true" : undefined}
                    className="min-w-0 flex-1 rounded-[4px] px-3 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card"
                  >
                    <span
                      className={cn(
                        "block truncate text-sm",
                        estActive ? "font-bold" : "font-semibold",
                      )}
                    >
                      {conv.titre}
                    </span>
                    {apercu ? (
                      <span
                        className={cn(
                          "block truncate text-xs",
                          estActive ? "text-encre/70" : "text-muted-foreground",
                        )}
                      >
                        {apercu}
                      </span>
                    ) : null}
                    {conv.cv ? (
                      <span
                        className={cn(
                          "mt-0.5 inline-flex items-center gap-1 font-mono text-[10px] font-bold",
                          estActive ? "text-encre/80" : "text-muted-foreground",
                        )}
                      >
                        <Icon nom="file" className="h-3 w-3" />
                        CV personnalisé
                      </span>
                    ) : null}
                  </button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Supprimer la conversation ${conv.titre}`}
                    title="Supprimer la conversation"
                    onClick={() => {
                      if (window.confirm(`Supprimer la conversation « ${conv.titre} » ?`)) {
                        onSupprimer(conv.id);
                      }
                    }}
                    className="opacity-60 transition-opacity hover:opacity-100 focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100 md:group-focus-within:opacity-100"
                  >
                    <Icon nom="trash" className="h-3.5 w-3.5" />
                  </Button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="border-t-2 border-line px-4 py-3">
          <Button variant="outline" size="sm" className="w-full justify-start" onClick={onOuvrirParametres}>
            <Icon nom="gear" className="h-3.5 w-3.5" />
            Paramètres
          </Button>
        </div>

        <div className="space-y-4 border-t-2 border-line px-4 py-3">
          <section aria-label="CV personnalisé" className="space-y-2">
            <h3 className="font-mono text-[10px] font-bold uppercase tracking-[0.14em] text-muted-foreground">
              CV de la conversation
            </h3>
            {cv ? (
              <div className="space-y-2">
                <div className="flex items-start gap-2">
                  <Badge variant="secondary" className="max-w-full items-start gap-1.5 py-1">
                    <Icon nom="file" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span className="min-w-0 break-all leading-4">{cv.nom}</span>
                  </Badge>
                </div>
                <Button variant="outline" size="sm" className="w-full" onClick={onRetirerCv}>
                  Revenir au CV du projet
                </Button>
              </div>
            ) : (
              <div>
                <Badge variant="outline">CV du projet</Badge>
              </div>
            )}

            <div
              onDrop={surDropCv}
              onDragOver={surDragOverCv}
              onDragLeave={() => setSurvolCv(false)}
              className={cn(
                "rounded-[5px] border-2 border-dashed p-2 transition-colors",
                survolCv
                  ? "border-bleu bg-jaune/30"
                  : "border-encre/40 dark:border-papier/40",
              )}
            >
              <input
                ref={inputCvRef}
                type="file"
                accept=".pdf,.docx,.txt,.md,.markdown"
                className="hidden"
                aria-label="Importer un CV personnalisé"
                onChange={(e) => {
                  const fichier = e.target.files?.[0];
                  e.target.value = "";
                  if (fichier) void traiterFichierCv(fichier);
                }}
              />
              <button
                type="button"
                disabled={chargementCv}
                onClick={() => inputCvRef.current?.click()}
                className="flex w-full flex-col items-center gap-1 rounded-[4px] px-2 py-2 text-center text-xs text-muted-foreground transition-colors hover:bg-jaune/40 hover:text-encre focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:cursor-wait disabled:opacity-60"
              >
                <Icon nom="upload" className="h-4 w-4" />
                <span className="font-semibold text-foreground/85">
                  {cv ? "Remplacer le CV" : "CV personnalisé (PDF, DOCX, TXT, MD)"}
                </span>
                <span>Déposer un fichier ici ou cliquer pour importer</span>
              </button>
            </div>
            {chargementCv ? (
              <p role="status" className="flex items-center gap-1.5 font-mono text-[10px] text-muted-foreground">
                <Icon nom="spinner" className="spinner h-3.5 w-3.5" />
                Extraction du CV en cours…
              </p>
            ) : null}
            {erreurCv ? (
              <p role="alert" className="text-xs font-semibold text-rouge dark:text-red-400">
                {erreurCv}
              </p>
            ) : null}
          </section>

        </div>

        <div className="space-y-2 border-t-2 border-line px-4 py-3">
          <p className="flex items-center gap-1.5 font-mono text-[10px] leading-4 text-muted-foreground">
            <Icon nom={syncServeur ? "check" : "file"} className="h-3 w-3 shrink-0" />
            {syncServeur
              ? "Conversations synchronisées (espace partagé)"
              : "Données stockées dans votre navigateur (mode local)"}
          </p>
          {authRequired ? (
            <div className="flex items-center justify-between gap-2">
              <span className="min-w-0 truncate font-mono text-[10px] text-muted-foreground">
                {utilisateur ? `Connecté : ${utilisateur}` : "Connecté"}
              </span>
              <Button variant="outline" size="sm" onClick={onDeconnexion}>
                <Icon nom="logout" className="h-3.5 w-3.5" />
                Se déconnecter
              </Button>
            </div>
          ) : null}
        </div>
        </div>
      </aside>
    </>
  );
}
