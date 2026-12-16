import { useRef, useState, type DragEvent } from "react";
import { ApiError, extraireCv, resetSuivi } from "../lib/api";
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
}: SidebarProps) {
  const [survolCv, setSurvolCv] = useState(false);
  const [chargementCv, setChargementCv] = useState(false);
  const [erreurCv, setErreurCv] = useState<string | null>(null);
  const [resetStatut, setResetStatut] = useState<{
    type: "ok" | "erreur";
    texte: string;
  } | null>(null);
  const [resetEnCours, setResetEnCours] = useState(false);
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

  async function reinitialiserSuivi() {
    if (resetEnCours) return;
    setResetEnCours(true);
    setResetStatut(null);
    try {
      await resetSuivi();
      setResetStatut({ type: "ok", texte: "Suivi Excel réinitialisé." });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onSessionExpiree();
        return;
      }
      setResetStatut({
        type: "erreur",
        texte:
          err instanceof ApiError
            ? err.detail
            : "Impossible de réinitialiser le suivi Excel.",
      });
    } finally {
      setResetEnCours(false);
    }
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
          "fixed inset-y-0 left-0 z-40 flex w-[300px] max-w-[85vw] flex-col border-r border-border bg-background shadow-xl transition-all duration-200 md:static md:z-auto md:max-w-none md:shrink-0 md:translate-x-0 md:overflow-hidden md:bg-muted/30 md:shadow-none",
          repliee ? "md:w-0 md:invisible md:opacity-0" : "md:w-[280px] md:opacity-100",
          ouvertMobile ? "translate-x-0" : "-translate-x-full max-md:invisible",
        )}
      >
        <div className="flex min-h-0 min-w-[280px] flex-1 flex-col">
        <div className="flex items-center justify-between gap-2 px-4 pb-2 pt-4">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Logo className="h-4 w-4" />
            </div>
            <span className="text-base font-semibold tracking-tight">JobPilot</span>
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
          <Button className="w-full justify-start" onClick={onNouvelle}>
            <Icon nom="plus" />
            Nouvelle conversation
          </Button>
        </div>

        <nav aria-label="Conversations" className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
          <ul className="space-y-0.5">
            {conversations.map((conv) => {
              const estActive = conv.id === etat.active_id;
              const dernier = conv.messages[conv.messages.length - 1];
              const apercu = dernier ? extraitApercu(dernier.content) : "";
              return (
                <li
                  key={conv.id}
                  className={cn(
                    "group flex items-center gap-1 rounded-lg pr-1 transition-colors",
                    estActive ? "bg-accent" : "hover:bg-accent/60",
                  )}
                >
                  <button
                    type="button"
                    onClick={() => onSelectionner(conv.id)}
                    aria-current={estActive ? "true" : undefined}
                    className="min-w-0 flex-1 rounded-lg px-3 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <span
                      className={cn(
                        "block truncate text-sm",
                        estActive ? "font-semibold" : "font-medium",
                      )}
                    >
                      {conv.titre}
                    </span>
                    {apercu ? (
                      <span className="block truncate text-xs text-muted-foreground">
                        {apercu}
                      </span>
                    ) : null}
                    {conv.cv ? (
                      <span className="mt-0.5 inline-flex items-center gap-1 text-[11px] text-muted-foreground">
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

        <div className="space-y-4 border-t border-border px-4 py-3">
          <section aria-label="CV personnalisé" className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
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
                "rounded-lg border border-dashed p-2 transition-colors",
                survolCv ? "border-ring bg-accent" : "border-border",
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
                className="flex w-full flex-col items-center gap-1 rounded-md px-2 py-2 text-center text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-wait disabled:opacity-60"
              >
                <Icon nom="upload" className="h-4 w-4" />
                <span className="font-medium text-foreground/85">
                  {cv ? "Remplacer le CV" : "CV personnalisé (PDF, DOCX, TXT, MD)"}
                </span>
                <span>Déposer un fichier ici ou cliquer pour importer</span>
              </button>
            </div>
            {chargementCv ? (
              <p role="status" className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <Icon nom="spinner" className="spinner h-3.5 w-3.5" />
                Extraction du CV en cours…
              </p>
            ) : null}
            {erreurCv ? (
              <p role="alert" className="text-xs text-destructive">
                {erreurCv}
              </p>
            ) : null}
          </section>

          <section aria-label="Suivi Excel" className="space-y-1.5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Suivi Excel
            </h3>
            <Button
              variant="outline"
              size="sm"
              className="w-full"
              onClick={() => void reinitialiserSuivi()}
              disabled={resetEnCours}
            >
              <Icon
                nom={resetEnCours ? "spinner" : "refresh"}
                className={cn("h-3.5 w-3.5", resetEnCours && "spinner")}
              />
              {resetEnCours ? "Réinitialisation…" : "Réinitialiser le suivi"}
            </Button>
            <p className="text-[11px] leading-4 text-muted-foreground">
              La sandbox Excel est remise à zéro depuis la démo.
            </p>
            {resetStatut ? (
              <p
                role={resetStatut.type === "erreur" ? "alert" : "status"}
                className={cn(
                  "text-xs",
                  resetStatut.type === "erreur" ? "text-destructive" : "text-emerald-600 dark:text-emerald-400",
                )}
              >
                {resetStatut.texte}
              </p>
            ) : null}
          </section>
        </div>

        <div className="space-y-2 border-t border-border px-4 py-3">
          <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <Icon nom={syncServeur ? "check" : "file"} className="h-3 w-3 shrink-0" />
            {syncServeur
              ? "Conversations synchronisées (espace partagé)"
              : "Données stockées dans votre navigateur (mode local)"}
          </p>
          {authRequired ? (
            <div className="flex items-center justify-between gap-2">
              <span className="min-w-0 truncate text-xs text-muted-foreground">
                {utilisateur ? `Connecté : ${utilisateur}` : "Connecté"}
              </span>
              <Button variant="ghost" size="sm" onClick={onDeconnexion}>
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
