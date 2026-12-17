import { useState, type FormEvent } from "react";
import { ApiError, login } from "../lib/api";
import { Button } from "./ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Logo } from "./Logo";

interface LoginProps {
  erreurInitiale?: string;
  onConnecte: (utilisateur: string | null) => void;
}

const CLASSES_CHAMP =
  "flex h-10 w-full rounded-[4px] border-2 border-line bg-background px-3 py-1 text-sm shadow-[inset_2px_2px_0_rgba(17,17,17,0.06)] placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:opacity-60";

export function Login({ erreurInitiale, onConnecte }: LoginProps) {
  const [identifiant, setIdentifiant] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [chargement, setChargement] = useState(false);
  const [erreur, setErreur] = useState<string | null>(erreurInitiale ?? null);

  async function soumettre(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (chargement) return;
    if (!identifiant.trim() || !motDePasse) {
      setErreur("Veuillez saisir votre identifiant et votre mot de passe.");
      return;
    }
    setErreur(null);
    setChargement(true);
    try {
      const res = await login(identifiant.trim(), motDePasse);
      onConnecte(res.user ?? null);
    } catch (err) {
      if (err instanceof ApiError) setErreur(err.detail);
      else setErreur("La connexion a échoué. Réessayez.");
    } finally {
      setChargement(false);
    }
  }

  return (
    <div className="relative flex min-h-full flex-col overflow-hidden bg-background">
      <div className="airmail shrink-0" aria-hidden="true" />
      <div
        className="pointer-events-none absolute inset-0 opacity-40"
        aria-hidden="true"
        style={{
          backgroundImage:
            "radial-gradient(hsl(var(--border)) 1px, transparent 1px)",
          backgroundSize: "18px 18px",
        }}
      />
      <main className="relative flex flex-1 items-center justify-center px-4 py-8 sm:py-12">
        <div className="w-full max-w-md">
          <div className="mb-3 flex items-center justify-between px-1 font-mono text-[10px] font-bold uppercase tracking-[0.16em] text-muted-foreground">
            <span className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 border-2 border-line bg-rouge" aria-hidden="true" />
              JobPilot
            </span>
            <span>Vol. JP-040</span>
          </div>

          <Card className="relative overflow-hidden rounded-[8px] shadow-hard-lg">
            <div className="relative overflow-hidden border-b-2 border-line bg-bleu px-5 py-5 text-white">
              <div
                className="soleil-trame absolute -right-9 -top-10 h-32 w-32 opacity-90"
                aria-hidden="true"
              />
              <Logo className="absolute right-4 top-4 h-12 w-12 rotate-12 text-papier" />
              <div className="relative flex items-center gap-3">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[5px] border-2 border-encre bg-jaune text-encre shadow-hard-sm">
                  <Logo className="h-6 w-6" />
                </div>
                <div className="min-w-0">
                  <p className="font-mono text-[10px] font-bold uppercase tracking-[0.2em] text-jaune">
                    Service postal aérien
                  </p>
                  <h1 className="font-display text-3xl font-extrabold leading-none tracking-tight">
                    JobPilot
                  </h1>
                </div>
              </div>
              <p className="relative mt-3 max-w-[16rem] text-sm font-medium text-papier">
                Votre assistant de recherche d'emploi
              </p>
              <p className="relative mt-2 inline-block rotate-[-1.5deg] border border-jaune px-1.5 py-0.5 font-mono text-[9.5px] font-bold uppercase tracking-[0.16em] text-jaune">
                Vol. JP-040 · Billet d'accès
              </p>
            </div>

            <div className="flex items-center gap-2 border-b-2 border-dashed border-line bg-background/50 px-5 py-2 font-mono text-[9.5px] font-bold uppercase tracking-[0.14em] text-muted-foreground">
              <span>Embarquement</span>
              <span className="ligne-vol min-w-0 flex-1" aria-hidden="true" />
              <span>N0 à N3</span>
            </div>

            <CardHeader className="pb-3 pt-4">
              <CardTitle className="font-display text-xl font-extrabold">Connexion</CardTitle>
              <CardDescription>Connectez-vous pour accéder à l'assistant.</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={soumettre} className="space-y-4" noValidate>
                <div className="space-y-1.5">
                  <label
                    htmlFor="identifiant"
                    className="font-mono text-[11px] font-bold uppercase tracking-[0.1em]"
                  >
                    Identifiant
                  </label>
                  <input
                    id="identifiant"
                    name="username"
                    type="text"
                    autoComplete="username"
                    autoFocus
                    value={identifiant}
                    onChange={(e) => setIdentifiant(e.target.value)}
                    className={CLASSES_CHAMP}
                    placeholder="Votre identifiant"
                    disabled={chargement}
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="mot-de-passe"
                    className="font-mono text-[11px] font-bold uppercase tracking-[0.1em]"
                  >
                    Mot de passe
                  </label>
                  <input
                    id="mot-de-passe"
                    name="password"
                    type="password"
                    autoComplete="current-password"
                    value={motDePasse}
                    onChange={(e) => setMotDePasse(e.target.value)}
                    className={CLASSES_CHAMP}
                    placeholder="Votre mot de passe"
                    disabled={chargement}
                  />
                </div>
                {erreur ? (
                  <p
                    role="alert"
                    className="rounded-[4px] border-2 border-rouge bg-rouge/10 px-3 py-2 font-mono text-xs font-bold leading-5 text-rouge dark:text-red-400"
                  >
                    {erreur}
                  </p>
                ) : null}
                <Button type="submit" className="h-10 w-full text-sm" disabled={chargement}>
                  {chargement ? "Connexion…" : "Se connecter"}
                </Button>
              </form>
            </CardContent>
          </Card>

          <p className="mt-4 text-center font-mono text-[9.5px] font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Ligne directe · Service postal aérien
          </p>
        </div>
      </main>
    </div>
  );
}
