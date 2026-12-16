import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, estAbandon, getMe, logout, streamChat } from "./lib/api";
import {
  ajouterMessage,
  appliquerEtape,
  attacherCv as attacherCvEtat,
  chargerPersistance,
  creerConversation,
  enregistrerMeta,
  fusionnerConversation,
  lireFin,
  lireMessageErreur,
  lireOutil,
  lireStatut,
  lireToken,
  metaVide,
  retirerCv as retirerCvEtat,
  sauvegarderPersistance,
  selectionnerConversation,
  supprimerConversation,
  supprimerMetasConv,
} from "./lib/store";
import type {
  ConversationCv,
  Etat,
  Etape,
  Live,
  MetaStockee,
  Metas,
  Niveau,
  Theme,
} from "./lib/types";
import { Chat } from "./components/Chat";
import { Icon } from "./components/icons";
import { Login } from "./components/Login";
import { Sidebar } from "./components/Sidebar";
import { Button } from "./components/ui/button";

type Auth =
  | { phase: "chargement" }
  | { phase: "login"; erreur?: string }
  | { phase: "app"; user: string | null; authRequired: boolean };

const MESSAGE_SESSION_EXPIREE = "Votre session a expiré. Veuillez vous reconnecter.";

export default function App() {
  const [initial] = useState(() => chargerPersistance());
  const [etat, setEtat] = useState<Etat>(initial.etat);
  const [metas, setMetas] = useState<Metas>(initial.metas);
  const [niveau, setNiveau] = useState<Niveau>(initial.niveau);
  const [theme, setTheme] = useState<Theme | null>(initial.theme);
  const [autoriserExcel, setAutoriserExcel] = useState(false);
  const [live, setLiveState] = useState<Live | null>(null);
  const [auth, setAuth] = useState<Auth>({ phase: "chargement" });
  const [menuOuvert, setMenuOuvert] = useState(false);
  const [focusSignal, setFocusSignal] = useState(0);

  const etatRef = useRef(etat);
  etatRef.current = etat;
  const liveRef = useRef<Live | null>(null);
  const niveauRef = useRef(niveau);
  niveauRef.current = niveau;
  const autoriserRef = useRef(autoriserExcel);
  autoriserRef.current = autoriserExcel;
  const abortRef = useRef<AbortController | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  // Persistance de l'état, des métadonnées, du niveau et du thème.
  useEffect(() => {
    sauvegarderPersistance({ etat, metas, niveau, theme });
  }, [etat, metas, niveau, theme]);

  // Thème clair / sombre (suit prefers-color-scheme tant que l'utilisateur n'a pas choisi).
  useEffect(() => {
    const media =
      typeof window !== "undefined" && typeof window.matchMedia === "function"
        ? window.matchMedia("(prefers-color-scheme: dark)")
        : null;
    const appliquer = () => {
      const sombre = theme === "dark" || (theme === null && media?.matches === true);
      document.documentElement.classList.toggle("dark", sombre);
    };
    appliquer();
    if (theme === null && media) {
      media.addEventListener?.("change", appliquer);
      return () => media.removeEventListener?.("change", appliquer);
    }
    return undefined;
  }, [theme]);

  // Écran mobile : Échap ferme le menu.
  useEffect(() => {
    if (!menuOuvert) return undefined;
    const surTouche = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOuvert(false);
    };
    window.addEventListener("keydown", surTouche);
    return () => window.removeEventListener("keydown", surTouche);
  }, [menuOuvert]);

  // Vérification de session au chargement.
  useEffect(() => {
    let vivant = true;
    getMe()
      .then((me) => {
        if (!vivant) return;
        if (me.auth_required && !me.authenticated) {
          setAuth({ phase: "login" });
        } else {
          setAuth({ phase: "app", user: me.user, authRequired: me.auth_required });
        }
      })
      .catch((err: unknown) => {
        if (!vivant) return;
        setAuth({
          phase: "login",
          erreur:
            err instanceof ApiError ? err.detail : "Impossible de vérifier la session.",
        });
      });
    return () => {
      vivant = false;
    };
  }, []);

  const majEtat = useCallback((updater: (e: Etat) => Etat) => {
    setEtat((prev) => {
      const next = updater(prev);
      etatRef.current = next;
      return next;
    });
  }, []);

  const majLive = useCallback((updater: (l: Live | null) => Live | null) => {
    const next = updater(liveRef.current);
    liveRef.current = next;
    setLiveState(next);
  }, []);

  const finaliserErreur = useCallback(
    (convId: string, message: string, partiel: string, etapes: Etape[]) => {
      const courant = etatRef.current;
      const conv = courant.conversations[convId];
      if (!conv) return;
      const contenu = partiel.trim() ? partiel : `⚠️ Erreur : ${message}`;
      const indexAssistant = conv.messages.length;
      const suivant: Etat = {
        ...courant,
        conversations: {
          ...courant.conversations,
          [convId]: {
            ...conv,
            messages: [...conv.messages, { role: "assistant", content: contenu }],
          },
        },
      };
      etatRef.current = suivant;
      setEtat(suivant);
      const meta: MetaStockee = { ...metaVide(), erreur: message, niveau: niveauRef.current };
      if (etapes.length > 0) meta.etapes = etapes;
      setMetas((m) => enregistrerMeta(m, convId, indexAssistant, meta));
    },
    [],
  );

  const terminer = useCallback(
    (convId: string, data: unknown) => {
      const fin = lireFin(data);
      const l = liveRef.current;
      if (!fin) {
        finaliserErreur(
          convId,
          "Réponse finale du serveur illisible.",
          l?.assistant ?? "",
          l?.etapes ?? [],
        );
        return;
      }
      const etapes = l?.etapes ?? [];
      if (fin.etat) {
        // fin.etat est construit depuis etatEnvoye : on ne remplace que la conversation
        // streamée pour préserver active_id, CV et suppressions faits pendant le stream.
        const suivant = fusionnerConversation(etatRef.current, fin.etat, convId);
        etatRef.current = suivant;
        setEtat(suivant);
        // Conversation supprimée pendant le stream : pas de meta orpheline.
        const convFinale = suivant.conversations[convId];
        if (convFinale) {
          const indexAssistant = Math.max(0, convFinale.messages.length - 1);
          const meta: MetaStockee = { ...fin.meta };
          if (etapes.length > 0) meta.etapes = etapes;
          setMetas((m) => enregistrerMeta(m, convId, indexAssistant, meta));
        }
        return;
      }
      // Repli si le serveur n'a pas renvoyé d'état : on committe localement.
      const courant = etatRef.current;
      const conv = courant.conversations[convId];
      if (!conv) return;
      const contenu =
        fin.message || l?.assistant || (fin.erreur ? `⚠️ Erreur : ${fin.erreur}` : "");
      const indexAssistant = conv.messages.length;
      const suivant: Etat = {
        ...courant,
        conversations: {
          ...courant.conversations,
          [convId]: {
            ...conv,
            messages: [...conv.messages, { role: "assistant", content: contenu }],
          },
        },
      };
      etatRef.current = suivant;
      setEtat(suivant);
      const meta: MetaStockee = { ...fin.meta };
      if (etapes.length > 0) meta.etapes = etapes;
      setMetas((m) => enregistrerMeta(m, convId, indexAssistant, meta));
    },
    [finaliserErreur],
  );

  const envoyer = useCallback(
    (question: string) => {
      const texte = question.trim();
      if (!texte || liveRef.current) return;
      const courant = etatRef.current;
      const convId = courant.active_id;
      if (!convId || !(convId in courant.conversations)) return;
      const etatEnvoye = courant;
      const niveauDemande = niveauRef.current;
      const excel = autoriserRef.current;
      setAutoriserExcel(false);

      const controller = new AbortController();
      abortRef.current = controller;
      majLive(() => ({ convId, assistant: "", etapes: [], erreur: "", running: true }));
      majEtat((e) => ajouterMessage(e, convId, "user", texte));

      void (async () => {
        let finRecue = false;
        try {
          await streamChat(
            {
              etat: etatEnvoye,
              question: texte,
              niveau: niveauDemande,
              autoriser_excel: excel,
            },
            (ev) => {
              if (ev.event === "token") {
                const t = lireToken(ev.data);
                if (t) {
                  majLive((l) =>
                    l && l.convId === convId ? { ...l, assistant: l.assistant + t } : l,
                  );
                }
              } else if (ev.event === "statut") {
                const t = lireStatut(ev.data);
                if (t) {
                  majLive((l) =>
                    l && l.convId === convId
                      ? { ...l, etapes: appliquerEtape(l.etapes, { type: "statut", texte: t }) }
                      : l,
                  );
                }
              } else if (ev.event === "outil") {
                const outil = lireOutil(ev.data);
                if (outil) {
                  majLive((l) =>
                    l && l.convId === convId
                      ? { ...l, etapes: appliquerEtape(l.etapes, { type: "outil", ...outil }) }
                      : l,
                  );
                }
              } else if (ev.event === "erreur") {
                const message = lireMessageErreur(ev.data);
                majLive((l) => (l && l.convId === convId ? { ...l, erreur: message } : l));
              } else if (ev.event === "fin") {
                finRecue = true;
                terminer(convId, ev.data);
              }
            },
            controller.signal,
          );
          if (!finRecue) {
            const l = liveRef.current;
            finaliserErreur(
              convId,
              "La réponse du serveur s'est interrompue de façon inattendue.",
              l?.assistant ?? "",
              l?.etapes ?? [],
            );
          }
        } catch (err) {
          const l = liveRef.current;
          if (estAbandon(err)) {
            finaliserErreur(convId, "Génération interrompue.", l?.assistant ?? "", l?.etapes ?? []);
          } else if (err instanceof ApiError && err.status === 401) {
            majLive(() => null);
            setAuth({ phase: "login", erreur: MESSAGE_SESSION_EXPIREE });
          } else {
            const message =
              err instanceof ApiError ? err.detail : "Une erreur réseau est survenue.";
            finaliserErreur(convId, message, l?.assistant ?? "", l?.etapes ?? []);
          }
        } finally {
          if (abortRef.current === controller) abortRef.current = null;
          majLive((l) => (l && l.convId === convId ? null : l));
        }
      })();
    },
    [finaliserErreur, majEtat, majLive, terminer],
  );

  const arreter = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const sessionExpiree = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    majLive(() => null);
    setAuth({ phase: "login", erreur: MESSAGE_SESSION_EXPIREE });
  }, [majLive]);

  const nouvelleConversation = useCallback(() => {
    majEtat((e) => creerConversation(e));
    setMenuOuvert(false);
    setFocusSignal((n) => n + 1);
  }, [majEtat]);

  const selectionner = useCallback(
    (id: string) => {
      majEtat((e) => selectionnerConversation(e, id));
      setMenuOuvert(false);
    },
    [majEtat],
  );

  const supprimer = useCallback(
    (id: string) => {
      if (liveRef.current?.convId === id) {
        abortRef.current?.abort();
        abortRef.current = null;
      }
      majEtat((e) => supprimerConversation(e, id));
      setMetas((m) => supprimerMetasConv(m, id));
    },
    [majEtat],
  );

  const attacherCv = useCallback(
    (cv: ConversationCv) => {
      majEtat((e) => attacherCvEtat(e, e.active_id, cv));
    },
    [majEtat],
  );

  const retirerCv = useCallback(() => {
    majEtat((e) => retirerCvEtat(e, e.active_id));
  }, [majEtat]);

  const deconnexion = useCallback(async () => {
    abortRef.current?.abort();
    abortRef.current = null;
    majLive(() => null);
    await logout();
    setMenuOuvert(false);
    setAuth({ phase: "login" });
  }, [majLive]);

  const basculerTheme = () => {
    const sombreActuel = document.documentElement.classList.contains("dark");
    setTheme(sombreActuel ? "light" : "dark");
  };
  const sombre =
    theme !== null
      ? theme === "dark"
      : typeof window !== "undefined" &&
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-color-scheme: dark)").matches;

  if (auth.phase === "chargement") {
    return (
      <div className="flex h-full items-center justify-center bg-background text-sm text-muted-foreground">
        <span className="flex items-center gap-2">
          <Icon nom="spinner" className="spinner h-4 w-4" />
          Chargement…
        </span>
      </div>
    );
  }

  if (auth.phase === "login") {
    return (
      <Login
        key={auth.erreur ?? "login"}
        erreurInitiale={auth.erreur}
        onConnecte={(utilisateur) =>
          setAuth({ phase: "app", user: utilisateur, authRequired: true })
        }
      />
    );
  }

  const titre = etat.conversations[etat.active_id]?.titre ?? "JobPilot";
  const enCours = live !== null;

  return (
    <div className="flex h-full min-h-0 overflow-hidden bg-background">
      <Sidebar
        etat={etat}
        ouvertMobile={menuOuvert}
        onFermerMobile={() => setMenuOuvert(false)}
        onNouvelle={nouvelleConversation}
        onSelectionner={selectionner}
        onSupprimer={supprimer}
        onAttacherCv={attacherCv}
        onRetirerCv={retirerCv}
        onSessionExpiree={sessionExpiree}
        authRequired={auth.authRequired}
        utilisateur={auth.user}
        onDeconnexion={() => void deconnexion()}
      />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-border px-2 md:px-4">
          <Button
            variant="ghost"
            size="icon-sm"
            className="md:hidden"
            aria-label="Ouvrir le menu"
            onClick={() => setMenuOuvert(true)}
          >
            <Icon nom="menu" />
          </Button>
          <h1 className="min-w-0 flex-1 truncate text-sm font-medium">{titre}</h1>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={sombre ? "Passer en thème clair" : "Passer en thème sombre"}
            title={sombre ? "Thème clair" : "Thème sombre"}
            onClick={basculerTheme}
          >
            <Icon nom={sombre ? "sun" : "moon"} />
          </Button>
          {auth.authRequired ? (
            <Button
              variant="ghost"
              size="sm"
              className="hidden sm:inline-flex"
              onClick={() => void deconnexion()}
            >
              <Icon nom="logout" className="h-3.5 w-3.5" />
              Se déconnecter
            </Button>
          ) : null}
        </header>
        <Chat
          etat={etat}
          metas={metas}
          live={live}
          enCours={enCours}
          niveau={niveau}
          onNiveau={setNiveau}
          autoriserExcel={autoriserExcel}
          onAutoriserExcel={setAutoriserExcel}
          onEnvoyer={envoyer}
          onArreter={arreter}
          composerRef={composerRef}
          focusSignal={focusSignal}
        />
      </div>
    </div>
  );
}
