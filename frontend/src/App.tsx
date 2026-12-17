import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  enregistrerConversation,
  estAbandon,
  getMe,
  listerConversations,
  logout,
  streamChat,
  supprimerConversationServeur,
} from "./lib/api";
import {
  ajouterMessage,
  appliquerEtape,
  attacherCv as attacherCvEtat,
  chargerPersistance,
  enregistrerMeta,
  fusionnerConversation,
  preparerNouvelleConversation,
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
import { lireSidebarRepliee, sauvegarderSidebarRepliee } from "./lib/sidebar";
import {
  calculerDiffSync,
  clePayloadSync,
  conversationsEnvoyables,
  depuisServeur,
} from "./lib/sync";
import type {
  ConversationCv,
  EffortRaisonnement,
  Etat,
  Etape,
  Live,
  MetaStockee,
  Metas,
  Niveau,
  TemplateCv,
  TemplateLettre,
  Theme,
} from "./lib/types";
import { Chat } from "./components/Chat";
import { Icon } from "./components/icons";
import { Login } from "./components/Login";
import { Logo } from "./components/Logo";
import { SettingsModal } from "./components/SettingsModal";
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
  const [templateCv, setTemplateCv] = useState<TemplateCv>(initial.templateCv);
  const [templateLettre, setTemplateLettre] = useState<TemplateLettre>(initial.templateLettre);
  const [theme, setTheme] = useState<Theme | null>(initial.theme);
  const [effortRaisonnement, setEffortRaisonnement] = useState<EffortRaisonnement>(
    initial.effortRaisonnement,
  );
  const [reduireAnimations, setReduireAnimations] = useState(initial.reduireAnimations);
  const [parametresOuverts, setParametresOuverts] = useState(false);
  const [live, setLiveState] = useState<Live | null>(null);
  const [auth, setAuth] = useState<Auth>({ phase: "chargement" });
  const [menuOuvert, setMenuOuvert] = useState(false);
  const [focusSignal, setFocusSignal] = useState(0);
  const [sidebarRepliee, setSidebarRepliee] = useState(() => lireSidebarRepliee());
  const [modeSync, setModeSync] = useState<"local" | "serveur">("local");

  const etatRef = useRef(etat);
  etatRef.current = etat;
  const metasRef = useRef(metas);
  metasRef.current = metas;
  const syncGenRef = useRef(0);
  const syncRef = useRef({
    prete: false,
    serveur: false,
    derniers: {} as Record<string, string>,
    enCours: false,
    aRefaire: false,
  });
  const enCours = live !== null;
  const liveRef = useRef<Live | null>(null);
  const niveauRef = useRef(niveau);
  niveauRef.current = niveau;
  const templateCvRef = useRef(templateCv);
  templateCvRef.current = templateCv;
  const templateLettreRef = useRef(templateLettre);
  templateLettreRef.current = templateLettre;
  const effortRaisonnementRef = useRef(effortRaisonnement);
  effortRaisonnementRef.current = effortRaisonnement;
  const abortRef = useRef<AbortController | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  // Persistance de l'état, des métadonnées, des réglages et du thème.
  useEffect(() => {
    sauvegarderPersistance({
      etat,
      metas,
      niveau,
      theme,
      templateCv,
      templateLettre,
      effortRaisonnement,
      reduireAnimations,
    });
  }, [etat, metas, niveau, theme, templateCv, templateLettre, effortRaisonnement, reduireAnimations]);

  // Réduction des animations : attribut global lu par index.css.
  useEffect(() => {
    const racine = document.documentElement;
    if (reduireAnimations) racine.setAttribute("data-reduire-animations", "true");
    else racine.removeAttribute("data-reduire-animations");
  }, [reduireAnimations]);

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
      if (e.key === "Escape" && !document.querySelector("dialog[open]")) {
        setMenuOuvert(false);
      }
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

  const sessionExpiree = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    majLive(() => null);
    setAuth({ phase: "login", erreur: MESSAGE_SESSION_EXPIREE });
  }, [majLive]);

  const lancerSync = useCallback(async () => {
    const s = syncRef.current;
    if (!s.prete || !s.serveur) return;
    if (s.enCours) {
      s.aRefaire = true;
      return;
    }
    s.enCours = true;
    const gen = syncGenRef.current;
    try {
      const diff = calculerDiffSync(etatRef.current, metasRef.current, s.derniers);
      for (const put of diff.puts) {
        if (gen !== syncGenRef.current) return;
        try {
          await enregistrerConversation(put.id, put.payload.conversation, put.payload.metas);
          if (gen !== syncGenRef.current) return;
          s.derniers[put.id] = put.cle;
        } catch (err) {
          if (err instanceof ApiError && err.status === 401) {
            sessionExpiree();
            return;
          }
          // échec ponctuel : retenté au prochain changement
        }
      }
      for (const id of diff.suppressions) {
        if (gen !== syncGenRef.current) return;
        try {
          await supprimerConversationServeur(id);
          if (gen !== syncGenRef.current) return;
          delete s.derniers[id];
        } catch (err) {
          if (err instanceof ApiError && err.status === 401) {
            sessionExpiree();
            return;
          }
        }
      }
    } finally {
      s.enCours = false;
      if (s.aRefaire && gen === syncGenRef.current) {
        s.aRefaire = false;
        void lancerSync();
      }
    }
  }, [sessionExpiree]);

  // Chargement initial depuis le serveur partagé (après auth), avec repli local.
  useEffect(() => {
    if (auth.phase !== "app") {
      syncGenRef.current += 1;
      syncRef.current = {
        prete: false,
        serveur: false,
        derniers: {},
        enCours: false,
        aRefaire: false,
      };
      setModeSync("local");
      return undefined;
    }
    let vivant = true;
    const gen = ++syncGenRef.current;
    syncRef.current = {
      prete: false,
      serveur: false,
      derniers: {},
      enCours: false,
      aRefaire: false,
    };
    setModeSync("local");

    const initialiser = async () => {
      try {
        const res = await listerConversations();
        if (!vivant || gen !== syncGenRef.current) return;
        const records = Array.isArray(res?.conversations) ? res.conversations : [];
        const etatLocal = etatRef.current;
        const metasLocal = metasRef.current;
        if (records.length > 0) {
          const fusion = depuisServeur(etatLocal, metasLocal, records);
          if (fusion) {
            if (fusion.change) {
              etatRef.current = fusion.etat;
              metasRef.current = fusion.metas;
              setEtat(fusion.etat);
              setMetas(fusion.metas);
            }
            syncRef.current.derniers = fusion.derniers;
          }
        } else {
          // Migration initiale : pousser les conversations locales utiles.
          for (const conv of conversationsEnvoyables(etatLocal)) {
            if (!vivant || gen !== syncGenRef.current) return;
            const metasConv = metasLocal[conv.id] ?? {};
            try {
              await enregistrerConversation(conv.id, conv, metasConv);
              if (!vivant || gen !== syncGenRef.current) return;
              syncRef.current.derniers[conv.id] = clePayloadSync(conv, metasConv);
            } catch (err) {
              if (err instanceof ApiError && err.status === 401) {
                if (vivant && gen === syncGenRef.current) sessionExpiree();
                return;
              }
            }
          }
        }
        if (!vivant || gen !== syncGenRef.current) return;
        syncRef.current.prete = true;
        syncRef.current.serveur = true;
        setModeSync("serveur");
      } catch (err) {
        if (!vivant || gen !== syncGenRef.current) return;
        if (err instanceof ApiError && err.status === 401) {
          sessionExpiree();
          return;
        }
        syncRef.current.prete = true;
        syncRef.current.serveur = false;
        setModeSync("local");
      }
    };
    void initialiser();
    return () => {
      vivant = false;
    };
  }, [auth.phase, sessionExpiree]);

  // Synchronisation debouncée des conversations utiles vers le serveur.
  useEffect(() => {
    if (auth.phase !== "app" || modeSync !== "serveur" || enCours) return undefined;
    const s = syncRef.current;
    if (!s.prete || !s.serveur) return undefined;
    const minuteur = window.setTimeout(() => {
      void lancerSync();
    }, 800);
    return () => window.clearTimeout(minuteur);
  }, [etat, metas, auth.phase, modeSync, enCours, lancerSync]);

  // Rafraîchissement partagé au retour de focus (sans casser un stream ni des modifs locales en attente).
  useEffect(() => {
    if (auth.phase !== "app") return undefined;
    const rafraichir = async () => {
      const s = syncRef.current;
      if (!s.prete || !s.serveur || s.enCours) return;
      if (liveRef.current !== null) return;
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      const gen = syncGenRef.current;
      try {
        const res = await listerConversations();
        if (gen !== syncGenRef.current || liveRef.current !== null) return;
        const records = Array.isArray(res?.conversations) ? res.conversations : [];
        if (records.length === 0) return;
        const etatLocal = etatRef.current;
        const metasLocal = metasRef.current;
        const diffLocal = calculerDiffSync(etatLocal, metasLocal, s.derniers);
        if (diffLocal.puts.length > 0 || diffLocal.suppressions.length > 0) return;
        const fusion = depuisServeur(etatLocal, metasLocal, records, {
          conserverActiveVide: true,
        });
        if (!fusion || !fusion.change) return;
        etatRef.current = fusion.etat;
        metasRef.current = fusion.metas;
        s.derniers = fusion.derniers;
        setEtat(fusion.etat);
        setMetas(fusion.metas);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401 && gen === syncGenRef.current) {
          sessionExpiree();
        }
      }
    };
    const surFocus = () => {
      void rafraichir();
    };
    const surVisibilite = () => {
      if (document.visibilityState === "visible") void rafraichir();
    };
    window.addEventListener("focus", surFocus);
    document.addEventListener("visibilitychange", surVisibilite);
    return () => {
      window.removeEventListener("focus", surFocus);
      document.removeEventListener("visibilitychange", surVisibilite);
    };
  }, [auth.phase, sessionExpiree]);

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
              template_cv: templateCvRef.current,
              template_lettre: templateLettreRef.current,
              reasoning_effort: effortRaisonnementRef.current,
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

  const nouvelleConversation = useCallback(() => {
    majEtat((e) => preparerNouvelleConversation(e));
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

  const basculerSidebar = () => {
    setSidebarRepliee((valeur) => {
      const suivante = !valeur;
      sauvegarderSidebarRepliee(suivante);
      return suivante;
    });
  };

  if (auth.phase === "chargement") {
    return (
      <div className="flex h-full flex-col overflow-hidden bg-background text-muted-foreground">
        <div className="airmail shrink-0" aria-hidden="true" />
        <div className="flex flex-1 items-center justify-center">
          <span className="flex items-center gap-2 border-2 border-line bg-card px-4 py-2 font-mono text-xs font-bold uppercase tracking-wider text-foreground shadow-hard-sm">
            <Icon nom="spinner" className="spinner h-4 w-4" />
            Chargement…
          </span>
        </div>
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
        repliee={sidebarRepliee}
        onToggleRepliee={basculerSidebar}
        syncServeur={modeSync === "serveur"}
        onOuvrirParametres={() => setParametresOuverts(true)}
      />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="airmail shrink-0" aria-hidden="true" />
        <header className="flex h-12 shrink-0 items-center gap-2 border-b-2 border-line bg-card px-2 text-card-foreground md:px-4">
          <Button
            variant="ghost"
            size="icon-sm"
            className="md:hidden"
            aria-label="Ouvrir le menu"
            onClick={() => setMenuOuvert(true)}
          >
            <Icon nom="menu" />
          </Button>
          {sidebarRepliee ? (
            <Button
              variant="ghost"
              size="icon-sm"
              className="hidden md:inline-flex"
              aria-label="Afficher la barre latérale"
              title="Afficher la barre latérale"
              aria-expanded={false}
              aria-controls="jobpilot-sidebar"
              onClick={basculerSidebar}
            >
              <Icon nom="sidebar" />
            </Button>
          ) : null}
          <span className="flex min-w-0 shrink-0 items-center gap-1.5">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[4px] border-2 border-line bg-bleu text-white shadow-hard-sm">
              <Logo className="h-4 w-4" />
            </span>
            <span className="font-display text-sm font-extrabold uppercase leading-none tracking-tight">
              JobPilot
            </span>
            <span className="hidden rounded-[3px] border border-line bg-jaune px-1 py-px font-mono text-[9px] font-bold leading-none text-encre lg:inline">
              JP-040
            </span>
          </span>
          <span className="hidden h-5 w-0.5 shrink-0 bg-encre/30 dark:bg-papier/30 sm:block" aria-hidden="true" />
          <h1 className="min-w-0 flex-1 truncate text-sm font-semibold">{titre}</h1>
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
          onEnvoyer={envoyer}
          onArreter={arreter}
          composerRef={composerRef}
          focusSignal={focusSignal}
        />
      </div>
      {parametresOuverts ? (
        <SettingsModal
          niveau={niveau}
          onNiveau={setNiveau}
          effortRaisonnement={effortRaisonnement}
          onEffortRaisonnement={setEffortRaisonnement}
          templateCv={templateCv}
          onTemplateCv={setTemplateCv}
          templateLettre={templateLettre}
          onTemplateLettre={setTemplateLettre}
          theme={theme}
          onTheme={setTheme}
          reduireAnimations={reduireAnimations}
          onReduireAnimations={setReduireAnimations}
          onFermer={() => setParametresOuverts(false)}
        />
      ) : null}
    </div>
  );
}
