import { useState, type FormEvent } from "react";
import { ApiError, login } from "../lib/api";
import { Button } from "./ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Icon } from "./icons";

interface LoginProps {
  erreurInitiale?: string;
  onConnecte: (utilisateur: string | null) => void;
}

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
    <div className="flex min-h-full flex-col items-center justify-center bg-background px-4 py-10">
      <div className="mb-6 flex flex-col items-center gap-2 text-center">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <Icon nom="sparkles" className="h-5 w-5" />
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">JobPilot</h1>
        <p className="text-sm text-muted-foreground">
          Votre assistant de recherche d'emploi
        </p>
      </div>
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>Connexion</CardTitle>
          <CardDescription>Connectez-vous pour accéder à l'assistant.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={soumettre} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="identifiant" className="text-sm font-medium">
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
                className="flex h-9 w-full rounded-lg border border-input bg-background px-3 py-1 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="Votre identifiant"
                disabled={chargement}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="mot-de-passe" className="text-sm font-medium">
                Mot de passe
              </label>
              <input
                id="mot-de-passe"
                name="password"
                type="password"
                autoComplete="current-password"
                value={motDePasse}
                onChange={(e) => setMotDePasse(e.target.value)}
                className="flex h-9 w-full rounded-lg border border-input bg-background px-3 py-1 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="Votre mot de passe"
                disabled={chargement}
              />
            </div>
            {erreur ? (
              <p
                role="alert"
                className="rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive"
              >
                {erreur}
              </p>
            ) : null}
            <Button type="submit" className="w-full" disabled={chargement}>
              {chargement ? "Connexion…" : "Se connecter"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
