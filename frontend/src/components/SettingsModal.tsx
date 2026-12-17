import { useEffect, useRef, type ReactNode } from "react";
import { cn } from "../lib/cn";
import { APERCUS_CV, APERCUS_LETTRE } from "../lib/templates";
import {
  EFFORTS_RAISONNEMENT,
  NIVEAUX,
  TEMPLATES_CV,
  TEMPLATES_LETTRE,
  type EffortRaisonnement,
  type Niveau,
  type TemplateCv,
  type TemplateLettre,
  type Theme,
} from "../lib/types";
import { ApercuCv, ApercuLettre } from "./ApercuTemplate";
import { Icon } from "./icons";

interface SettingsModalProps {
  niveau: Niveau;
  onNiveau: (niveau: Niveau) => void;
  effortRaisonnement: EffortRaisonnement;
  onEffortRaisonnement: (effort: EffortRaisonnement) => void;
  templateCv: TemplateCv;
  onTemplateCv: (template: TemplateCv) => void;
  templateLettre: TemplateLettre;
  onTemplateLettre: (template: TemplateLettre) => void;
  theme: Theme | null;
  onTheme: (theme: Theme | null) => void;
  reduireAnimations: boolean;
  onReduireAnimations: (valeur: boolean) => void;
  onFermer: () => void;
}

const COULEURS_NIVEAU: Record<string, string> = {
  "0": "border-line bg-rouge text-white",
  "1": "border-line bg-jaune text-encre",
  "2": "border-line bg-bleu text-white",
  "3": "border-line bg-vert text-encre",
};

const OPTIONS_THEME: { valeur: string; libelle: string; theme: Theme | null }[] = [
  { valeur: "systeme", libelle: "Système", theme: null },
  { valeur: "light", libelle: "Clair", theme: "light" },
  { valeur: "dark", libelle: "Sombre", theme: "dark" },
];

const CARTE =
  "flex h-full flex-col rounded-[6px] border-2 bg-background transition-all peer-focus-visible:outline-none peer-focus-visible:ring-2 peer-focus-visible:ring-bleu peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-card";
const CARTE_ACTIVE = "border-bleu shadow-[2px_2px_0_var(--hard-shadow)]";
const CARTE_INACTIVE =
  "border-encre/25 hover:border-encre/60 dark:border-papier/25 dark:hover:border-papier/60";

function Groupe({
  titre,
  description,
  children,
}: {
  titre: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <fieldset className="min-w-0 space-y-2.5">
      <legend className="font-display text-sm font-extrabold uppercase tracking-tight">
        {titre}
      </legend>
      {description ? <p className="-mt-1.5 text-xs text-muted-foreground">{description}</p> : null}
      {children}
    </fieldset>
  );
}

function Coche({ actif }: { actif: boolean }) {
  if (!actif) return null;
  return (
    <span
      aria-hidden="true"
      className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 border-line bg-bleu text-white"
    >
      <Icon nom="check" className="h-3 w-3" />
    </span>
  );
}

export function SettingsModal({
  niveau,
  onNiveau,
  effortRaisonnement,
  onEffortRaisonnement,
  templateCv,
  onTemplateCv,
  templateLettre,
  onTemplateLettre,
  theme,
  onTheme,
  reduireAnimations,
  onReduireAnimations,
  onFermer,
}: SettingsModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const fermerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;
    const focusAvant = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (!dialog.open) {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
    }
    fermerRef.current?.focus();
    return () => {
      if (dialog.open) {
        if (typeof dialog.close === "function") dialog.close();
        else dialog.removeAttribute("open");
      }
      if (focusAvant && document.contains(focusAvant)) focusAvant.focus();
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="parametres-titre"
      aria-modal="true"
      onCancel={(e) => {
        e.preventDefault();
        onFermer();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onFermer();
      }}
      className="m-auto w-[calc(100vw-1rem)] max-w-2xl overflow-hidden rounded-[10px] border-2 border-line bg-card p-0 text-card-foreground shadow-hard-lg backdrop:bg-black/55 open:flex open:max-h-[92vh] open:flex-col"
    >
      <div className="flex shrink-0 items-center justify-between gap-3 border-b-2 border-line bg-jaune px-4 py-3 text-encre md:px-6">
        <div className="min-w-0">
          <h2
            id="parametres-titre"
            className="font-display text-lg font-extrabold uppercase leading-tight tracking-tight"
          >
            Paramètres
          </h2>
          <p className="font-mono text-[10px] font-bold uppercase tracking-[0.14em] text-encre/70">
            Réglages de l'agent
          </p>
        </div>
        <button
          ref={fermerRef}
          type="button"
          onClick={onFermer}
          aria-label="Fermer les paramètres"
          title="Fermer"
          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[5px] border-2 border-encre bg-card text-card-foreground shadow-[2px_2px_0_var(--hard-shadow)] transition-all hover:bg-secondary hover:text-secondary-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bleu focus-visible:ring-offset-2 active:translate-x-[1px] active:translate-y-[1px] active:shadow-none"
        >
          <Icon nom="x" />
        </button>
      </div>

      <div className="min-h-0 flex-1 space-y-6 overflow-y-auto px-4 py-5 md:px-6">
        <Groupe titre="Niveau d'agent">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {NIVEAUX.map((n) => (
              <label key={n.valeur} className="relative block cursor-pointer">
                <input
                  type="radio"
                  name="niveau-agent"
                  value={n.valeur}
                  checked={niveau === n.valeur}
                  onChange={() => onNiveau(n.valeur)}
                  className="peer sr-only"
                />
                <span
                  className={cn(
                    CARTE,
                    "gap-1.5 p-2.5",
                    niveau === n.valeur ? CARTE_ACTIVE : CARTE_INACTIVE,
                  )}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span
                      className={cn(
                        "inline-flex items-center rounded-[3px] border-2 px-1.5 py-0.5 font-mono text-[10px] font-bold leading-none",
                        COULEURS_NIVEAU[String(n.valeur)],
                      )}
                    >
                      N{n.valeur}
                    </span>
                    <Coche actif={niveau === n.valeur} />
                  </span>
                  <span className="font-display text-xs font-bold leading-tight">
                    {n.libelle.replace(/^N\d\s*:\s*/, "")}
                  </span>
                  <span className="text-[11px] leading-snug text-muted-foreground">
                    {n.description}
                  </span>
                </span>
              </label>
            ))}
          </div>
        </Groupe>

        <Groupe
          titre="Effort de raisonnement"
          description={
            "Faible privilégie la rapidité et le coût, élevé privilégie la profondeur."
          }
        >
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {EFFORTS_RAISONNEMENT.map((e) => (
              <label key={e.valeur} className="relative block cursor-pointer">
                <input
                  type="radio"
                  name="effort-raisonnement"
                  value={e.valeur}
                  checked={effortRaisonnement === e.valeur}
                  onChange={() => onEffortRaisonnement(e.valeur)}
                  className="peer sr-only"
                />
                <span
                  className={cn(
                    CARTE,
                    "gap-1 p-3",
                    effortRaisonnement === e.valeur ? CARTE_ACTIVE : CARTE_INACTIVE,
                  )}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="font-display text-sm font-bold">{e.libelle}</span>
                    <Coche actif={effortRaisonnement === e.valeur} />
                  </span>
                  <span className="text-[11px] leading-snug text-muted-foreground">
                    {e.description}
                  </span>
                </span>
              </label>
            ))}
          </div>
        </Groupe>

        <Groupe titre="Template de CV" description="Style appliqué aux CV générés.">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {TEMPLATES_CV.map((t) => {
              const actif = templateCv === t.valeur;
              return (
                <label key={t.valeur} className="relative block cursor-pointer">
                  <input
                    type="radio"
                    name="template-cv"
                    value={t.valeur}
                    checked={actif}
                    onChange={() => onTemplateCv(t.valeur)}
                    className="peer sr-only"
                  />
                  <span
                    className={cn(
                      CARTE,
                      "gap-2 p-2.5",
                      actif ? CARTE_ACTIVE : CARTE_INACTIVE,
                    )}
                  >
                    <span className="flex items-center justify-between gap-2">
                      <span className="font-display text-sm font-bold">{t.libelle}</span>
                      <Coche actif={actif} />
                    </span>
                    <ApercuCv template={t.valeur} />
                    <span className="text-[11px] leading-snug text-muted-foreground">
                      {APERCUS_CV[t.valeur].description}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </Groupe>

        <Groupe titre="Template de lettre" description="Style appliqué aux lettres générées.">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {TEMPLATES_LETTRE.map((t) => {
              const actif = templateLettre === t.valeur;
              return (
                <label key={t.valeur} className="relative block cursor-pointer">
                  <input
                    type="radio"
                    name="template-lettre"
                    value={t.valeur}
                    checked={actif}
                    onChange={() => onTemplateLettre(t.valeur)}
                    className="peer sr-only"
                  />
                  <span
                    className={cn(
                      CARTE,
                      "gap-2 p-2.5",
                      actif ? CARTE_ACTIVE : CARTE_INACTIVE,
                    )}
                  >
                    <span className="flex items-center justify-between gap-2">
                      <span className="font-display text-sm font-bold">{t.libelle}</span>
                      <Coche actif={actif} />
                    </span>
                    <ApercuLettre template={t.valeur} />
                    <span className="text-[11px] leading-snug text-muted-foreground">
                      {APERCUS_LETTRE[t.valeur].description}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </Groupe>

        <Groupe titre="Apparence">
          <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Thème">
            {OPTIONS_THEME.map((opt) => {
              const actif = theme === opt.theme;
              return (
                <label key={opt.valeur} className="relative block cursor-pointer">
                  <input
                    type="radio"
                    name="theme-interface"
                    value={opt.valeur}
                    checked={actif}
                    onChange={() => onTheme(opt.theme)}
                    className="peer sr-only"
                  />
                  <span
                    className={cn(
                      CARTE,
                      "flex-row items-center justify-between gap-2 p-2.5",
                      actif ? CARTE_ACTIVE : CARTE_INACTIVE,
                    )}
                  >
                    <span className="font-display text-xs font-bold sm:text-sm">{opt.libelle}</span>
                    <Coche actif={actif} />
                  </span>
                </label>
              );
            })}
          </div>
        </Groupe>

        <Groupe titre="Animations">
          <label className="flex cursor-pointer items-center justify-between gap-4 rounded-[6px] border-2 border-encre/25 bg-background p-3 transition-colors hover:border-encre/60 dark:border-papier/25 dark:hover:border-papier/60">
            <span className="min-w-0">
              <span className="block font-display text-sm font-bold">Réduire les animations</span>
              <span className="block text-[11px] leading-snug text-muted-foreground">
                Coupe les transitions et animations de l'interface.
              </span>
            </span>
            <span className="relative inline-flex shrink-0">
              <input
                type="checkbox"
                role="switch"
                checked={reduireAnimations}
                onChange={(e) => onReduireAnimations(e.target.checked)}
                className="peer sr-only"
              />
              <span className="h-6 w-11 rounded-full border-2 border-line bg-muted transition-colors peer-checked:bg-bleu peer-focus-visible:ring-2 peer-focus-visible:ring-bleu peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-card" />
              <span className="pointer-events-none absolute left-[3px] top-[3px] h-3.5 w-3.5 rounded-full border-2 border-line bg-card transition-transform peer-checked:translate-x-5 peer-checked:bg-white" />
            </span>
          </label>
        </Groupe>
      </div>
    </dialog>
  );
}
