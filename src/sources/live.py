from __future__ import annotations

import json
import re
import threading
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from src.config import Settings
from src.config import settings as default_settings
from src.matching import score_lieu
from src.offres_meta import url_sure
from src.rag.corpus import inferer_contrat
from src.rag.tokenize import normaliser
from src.schemas import Offre
from src.sources.jooble import JoobleSource, _propre

USER_AGENT = "jobpilot/0.1 (projet academique)"
LBA_URL = "https://api.apprentissage.beta.gouv.fr/api/job/v1/search"
NOMS_LISIBLES = {
    "jooble": "Jooble",
    "labonnealternance": "La bonne alternance",
}

MOTS_VIDES = {
    "de", "du", "des", "la", "le", "les", "un", "une", "et", "ou", "en", "au", "aux",
    "pour", "avec", "sur", "dans", "chez", "offre", "offres", "stage", "alternance",
    "alternant", "alternante", "emploi", "poste",
}

VILLES: dict[str, tuple[float, float]] = {
    "paris": (48.8566, 2.3522),
    "lyon": (45.7640, 4.8357),
    "marseille": (43.2965, 5.3698),
    "toulouse": (43.6047, 1.4442),
    "bordeaux": (44.8378, -0.5792),
    "lille": (50.6292, 3.0573),
    "nantes": (47.2184, -1.5536),
    "rennes": (48.1173, -1.6778),
    "strasbourg": (48.5734, 7.7521),
    "montpellier": (43.6108, 3.8767),
    "nice": (43.7102, 7.2620),
    "grenoble": (45.1885, 5.7245),
    "rouen": (49.4432, 1.0999),
    "aix-en-provence": (43.5297, 5.4474),
    "angers": (47.4784, -0.5632),
    "annecy": (45.8992, 6.1294),
    "avignon": (43.9493, 4.8055),
    "besancon": (47.2378, 6.0241),
    "brest": (48.3904, -4.4861),
    "caen": (49.1829, -0.3707),
    "clermont-ferrand": (45.7772, 3.0870),
    "dijon": (47.3220, 5.0415),
    "le-havre": (49.4944, 0.1079),
    "le-mans": (48.0061, 0.1996),
    "metz": (49.1193, 6.1757),
    "nancy": (48.6921, 6.1844),
    "orleans": (47.9029, 1.9093),
    "pau": (43.2951, -0.3708),
    "perpignan": (42.6887, 2.8948),
    "poitiers": (46.5802, 0.3404),
    "reims": (49.2583, 4.0317),
    "saint-etienne": (45.4397, 4.3872),
    "toulon": (43.1242, 5.9280),
    "tours": (47.3941, 0.6848),
    "villeurbanne": (45.7719, 4.8902),
}

_IDF_DEPTS = re.compile(r"\b(?:75|92|93|94)\d{3}\b")


def _tokens_significatifs(requete: str) -> list[str]:
    return [
        mot
        for mot in re.findall(r"[a-z0-9]+", normaliser(requete or ""))
        if len(mot) >= 3 and mot not in MOTS_VIDES
    ]


def _est_idf(ville_normalisee: str) -> bool:
    return (
        ville_normalisee in ("paris", "idf", "ile-de-france")
        or "paris" in ville_normalisee
        or "ile-de-france" in ville_normalisee
    )


def _aplatir_codes(valeur: Any) -> list[str]:
    if isinstance(valeur, str):
        return [valeur] if valeur else []
    if isinstance(valeur, (list, tuple, set)):
        codes: list[str] = []
        for element in valeur:
            codes.extend(_aplatir_codes(element))
        return codes
    return []


def _coordonnees(ville: str) -> tuple[float, float] | None:
    ville_normalisee = normaliser(ville or "").strip()
    if not ville_normalisee:
        return None
    if _est_idf(ville_normalisee):
        return VILLES["paris"]
    if ville_normalisee in VILLES:
        return VILLES[ville_normalisee]
    for nom in sorted(VILLES, key=len, reverse=True):
        if nom in ville_normalisee:
            return VILLES[nom]
    return None


def _ville_correspond(ville_offre: str, ville_recherchee: str, geolocalise_paris: bool) -> bool:
    if not ville_recherchee:
        return True
    cible = normaliser(ville_recherchee)
    adresse = normaliser(ville_offre or "")
    if _est_idf(cible):
        if geolocalise_paris:
            return True
        return "paris" in adresse or bool(_IDF_DEPTS.search(adresse))
    return cible in adresse


class RechercheOffresLive:
    """Recherche d'offres sur les APIs live gratuites avec repli snapshot côté appelant."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        cache_ttl: float = 600.0,
        cache_ttl_negatif: float = 30.0,
        cache_max_entrees: int = 64,
        timeout: float = 8.0,
        max_appels_jooble_jour: int = 100,
    ) -> None:
        self.settings = settings or default_settings
        self.cache_ttl = cache_ttl
        self.cache_ttl_negatif = cache_ttl_negatif
        self.cache_max_entrees = cache_max_entrees
        self.timeout = timeout
        # Cle Jooble gratuite : 100 requetes/jour. Compteur UTC, hors cache et hors LBA.
        self.max_appels_jooble_jour = max_appels_jooble_jour
        self._jour_jooble = None
        self._appels_jooble_jour = 0
        self._cache: dict[tuple[str, str, str, str, int], tuple[float, Any]] = {}
        self._lock = threading.Lock()

    @classmethod
    def depuis_env(cls, settings: Settings | None = None) -> RechercheOffresLive | None:
        s = settings or default_settings
        if str(getattr(s, "jobpilot_live_jobs", "1")).strip() == "0":
            return None
        cle_lba = getattr(s, "la_bonne_alternance_api_key", "") or ""
        cle_jooble = getattr(s, "jooble_api_key", "") or ""
        if not cle_lba and not cle_jooble:
            return None
        return cls(s)

    def _cle(self, source: str, requete: str, contrat: str, ville: str, limite: int):
        return (
            source,
            normaliser(requete or "").strip(),
            (contrat or "").strip().lower(),
            normaliser(ville or "").strip(),
            int(limite),
        )

    def _lire_cache(self, cle: tuple) -> tuple[bool, Any]:
        maintenant = time.monotonic()
        with self._lock:
            entree = self._cache.get(cle)
            if entree is None:
                return False, None
            expiration, valeur = entree
            if maintenant >= expiration:
                self._cache.pop(cle, None)
                return False, None
            return True, valeur

    def _ecrire_cache(self, cle: tuple, valeur: Any) -> None:
        positif = isinstance(valeur, dict) and bool(valeur.get("offres"))
        ttl = self.cache_ttl if positif else self.cache_ttl_negatif
        expiration = time.monotonic() + ttl
        with self._lock:
            self._cache.pop(cle, None)
            self._cache[cle] = (expiration, valeur)
            while len(self._cache) > self.cache_max_entrees:
                self._cache.pop(next(iter(self._cache)))

    def _sources_configurees(self, contrat: str) -> list[str]:
        cle_lba = getattr(self.settings, "la_bonne_alternance_api_key", "") or ""
        cle_jooble = getattr(self.settings, "jooble_api_key", "") or ""
        sources: list[str] = []
        if contrat != "stage" and cle_lba:
            sources.append("labonnealternance")
        if cle_jooble:
            sources.append("jooble")
        return sources

    def _masquer_secrets(self, texte: str) -> str:
        for secret in (
            getattr(self.settings, "la_bonne_alternance_api_key", "") or "",
            getattr(self.settings, "jooble_api_key", "") or "",
        ):
            if secret:
                texte = texte.replace(secret, "***")
        return texte

    def rechercher(
        self,
        requete: str,
        contrat: str = "tous",
        ville: str = "",
        limite: int = 8,
    ) -> dict[str, Any] | None:
        try:
            requete = str(requete or "")
            contrat = str(contrat or "tous")
            ville = str(ville or "")
            fournisseurs = self._sources_configurees(contrat)
            if not fournisseurs:
                return None
            for source in fournisseurs:
                cle = self._cle(source, requete, contrat, ville, limite)
                touche, valeur = self._lire_cache(cle)
                if touche:
                    if valeur is not None and valeur.get("offres"):
                        return {"source": valeur["source"], "offres": list(valeur["offres"])}
                    continue
                if source == "labonnealternance":
                    offres = self._chercher_lba(requete, contrat, ville, limite)
                else:
                    offres = self._chercher_jooble(requete, contrat, ville, limite)
                if offres:
                    resultat = {"source": source, "offres": list(offres)}
                    self._ecrire_cache(cle, resultat)
                    return {"source": source, "offres": list(offres)}
                self._ecrire_cache(cle, None)
            return None
        except Exception:  # noqa: BLE001 - le live ne doit jamais casser l'appelant
            return None

    def rechercher_detail(
        self,
        requete: str,
        contrat: str = "tous",
        ville: str = "",
        limite: int = 8,
    ) -> dict[str, Any]:
        """Recherche tous les fournisseurs applicables avec diagnostic par fournisseur."""
        try:
            requete = str(requete or "")
            contrat = str(contrat or "tous")
            ville = str(ville or "")
            limite = int(limite)
            if str(getattr(self.settings, "jobpilot_live_jobs", "1")).strip() == "0":
                return {
                    "offres": [],
                    "source": "",
                    "sources": [],
                    "noms_sources": [],
                    "fournisseurs": [],
                    "erreur": (
                        "recherche live désactivée (JOBPILOT_LIVE_JOBS=0) ; "
                        "aucune offre snapshot n'est utilisée."
                    ),
                }
            fournisseurs_configures = self._sources_configurees(contrat)
            if not fournisseurs_configures:
                return {
                    "offres": [],
                    "source": "",
                    "sources": [],
                    "noms_sources": [],
                    "fournisseurs": [],
                    "erreur": (
                        "recherche live indisponible : clés Jooble et La bonne alternance "
                        "absentes pour ce contrat ; aucune offre snapshot n'est utilisée."
                    ),
                }
            details: list[dict[str, Any]] = []
            offres: list[Offre] = []
            sources_ok: list[str] = []
            for source in fournisseurs_configures:
                try:
                    detail = self._fournisseur_detail(source, requete, contrat, ville, limite)
                except Exception as exc:  # noqa: BLE001 - un fournisseur ne bloque pas l'autre
                    detail = {
                        "source": source,
                        "offres": [],
                        "statut": "erreur",
                        "erreur": f"erreur inattendue ({type(exc).__name__})",
                    }
                details.append(
                    {
                        "source": source,
                        "nom": NOMS_LISIBLES[source],
                        "statut": detail["statut"],
                        "nombre": len(detail["offres"]),
                        "erreur": self._masquer_secrets(detail["erreur"]),
                    }
                )
                if detail["offres"]:
                    sources_ok.append(source)
                    offres.extend(detail["offres"])
            noms_ok = [NOMS_LISIBLES[source] for source in sources_ok]
            if offres:
                return {
                    "offres": offres,
                    "source": " + ".join(noms_ok),
                    "sources": sources_ok,
                    "noms_sources": noms_ok,
                    "fournisseurs": details,
                }
            if any(detail["statut"] == "erreur" for detail in details):
                morceaux = [
                    f"{detail['nom']} : {detail['erreur'] or 'échec'}"
                    for detail in details
                ]
                message = "échec de la recherche live : " + " ; ".join(morceaux)
            else:
                morceaux = [
                    f"{detail['nom']} : {detail['erreur'] or 'aucune offre'}"
                    for detail in details
                ]
                message = "aucune offre live trouvée (" + " ; ".join(morceaux) + ")"
            return {
                "offres": [],
                "source": "",
                "sources": [],
                "noms_sources": [],
                "fournisseurs": details,
                "erreur": self._masquer_secrets(message),
            }
        except Exception as exc:  # noqa: BLE001 - jamais de clé dans le message
            return {
                "offres": [],
                "source": "",
                "sources": [],
                "noms_sources": [],
                "fournisseurs": [],
                "erreur": (
                    f"erreur inattendue lors de la recherche live ({type(exc).__name__}) ; "
                    "aucune offre snapshot n'est utilisée."
                ),
            }

    def _fournisseur_detail(
        self, source: str, requete: str, contrat: str, ville: str, limite: int
    ) -> dict[str, Any]:
        cle = self._cle(source, requete, contrat, ville, limite)
        touche, valeur = self._lire_cache(cle)
        if touche:
            if valeur is None:
                return {
                    "source": source,
                    "offres": [],
                    "statut": "vide",
                    "erreur": "aucune offre (cache récent)",
                }
            offres = list(valeur.get("offres") or [])
            erreur = str(valeur.get("erreur") or "")
            if offres:
                return {
                    "source": source,
                    "offres": offres,
                    "statut": "ok",
                    "erreur": "",
                }
            return {
                "source": source,
                "offres": [],
                "statut": "erreur" if erreur else "vide",
                "erreur": erreur or "aucune offre (cache récent)",
            }
        if source == "labonnealternance":
            offres, erreur = self._chercher_lba_detail(requete, contrat, ville, limite)
        else:
            offres, erreur = self._chercher_jooble_detail(requete, contrat, ville, limite)
        erreur = self._masquer_secrets(erreur) if erreur else ""
        if offres:
            self._ecrire_cache(cle, {"source": source, "offres": list(offres)})
            return {"source": source, "offres": offres, "statut": "ok", "erreur": ""}
        if erreur:
            self._ecrire_cache(cle, {"source": source, "offres": [], "erreur": erreur})
        else:
            self._ecrire_cache(cle, None)
        return {
            "source": source,
            "offres": [],
            "statut": "erreur" if erreur else "vide",
            "erreur": erreur,
        }

    # ------------------------------------------------------------------
    # La bonne alternance
    # ------------------------------------------------------------------

    def _chercher_lba(
        self, requete: str, contrat: str, ville: str, limite: int
    ) -> list[Offre] | None:
        offres, erreur = self._chercher_lba_detail(requete, contrat, ville, limite)
        if erreur:
            return None
        return offres

    def _chercher_lba_detail(
        self, requete: str, contrat: str, ville: str, limite: int
    ) -> tuple[list[Offre], str]:
        if contrat == "stage":
            return [], ""
        cle_api = getattr(self.settings, "la_bonne_alternance_api_key", "") or ""
        if not cle_api:
            return [], "clé API absente"
        params: dict[str, Any] = {}
        coordonnees = _coordonnees(ville)
        geolocalise_paris = False
        if coordonnees is not None:
            params["latitude"] = coordonnees[0]
            params["longitude"] = coordonnees[1]
            params["radius"] = 30
            geolocalise_paris = _est_idf(normaliser(ville or ""))
        headers = {
            "Authorization": f"Bearer {cle_api}",
            "User-Agent": USER_AGENT,
        }
        try:
            response = httpx.get(LBA_URL, params=params, headers=headers, timeout=self.timeout)
        except httpx.TimeoutException:
            return [], "délai d'attente dépassé (timeout)"
        except httpx.RequestError:
            return [], "erreur réseau"
        except Exception as exc:  # noqa: BLE001 - pas de message brut (peut contenir des secrets)
            return [], f"erreur inattendue ({type(exc).__name__})"
        status = int(getattr(response, "status_code", 200) or 200)
        if status in (401, 403):
            return [], (
                f"accès refusé (HTTP {status}) : clé La bonne alternance invalide ou non autorisée"
            )
        if status == 429:
            return [], "limite d'appels atteinte (HTTP 429, 60 appels/min)"
        if status >= 500:
            return [], f"service La bonne alternance indisponible (HTTP {status})"
        if status >= 400:
            return [], f"erreur HTTP {status}"
        try:
            data = response.json()
        except Exception:  # noqa: BLE001 - JSON invalide
            return [], "réponse JSON invalide"
        if not isinstance(data, dict):
            return [], "réponse invalide"
        jobs = data.get("jobs") or []
        if not isinstance(jobs, list):
            return [], "réponse invalide"

        tokens = _tokens_significatifs(requete)
        offres: list[Offre] = []
        for job in jobs:
            if not isinstance(job, dict):
                continue
            offre = self._mapper_lba(job)
            if offre is None:
                continue
            offer_brute = job.get("offer")
            rome_codes = (
                offer_brute.get("rome_codes") if isinstance(offer_brute, dict) else None
            )
            if not self._filtre_mots_cles(offre, rome_codes, tokens):
                continue
            if not _ville_correspond(offre.ville, ville, geolocalise_paris):
                continue
            offres.append(offre)
            if len(offres) >= limite:
                break
        return offres, ""

    def _mapper_lba(self, job: dict[str, Any]) -> Offre | None:
        try:
            identifier = job.get("identifier") or {}
            source_id_brut = identifier.get("id") or identifier.get("partner_job_id") or ""
            source_id = str(source_id_brut).strip()
            offer = job.get("offer") or {}
            titre = _propre(str(offer.get("title") or ""))
            if not source_id or not titre:
                return None
            workplace = job.get("workplace") or {}
            location = workplace.get("location") or {}
            entreprise = _propre(
                str(
                    workplace.get("name")
                    or workplace.get("brand")
                    or workplace.get("legal_name")
                    or ""
                )
            )
            ville = _propre(str(location.get("address") or ""))
            apply = job.get("apply") or {}
            url = url_sure(apply.get("url"))
            publication = offer.get("publication") or {}
            date_publication = str(publication.get("creation") or "")
            description = _propre(str(offer.get("description") or ""))[:1000]
            return Offre(
                id=f"labonnealternance:{source_id}",
                source="labonnealternance",
                source_id=source_id,
                titre=titre,
                entreprise=entreprise,
                ville=ville,
                contrat="Alternance",
                description=description,
                salaire="",
                url=url,
                date_publication=date_publication,
                raw={**job, "source": "La bonne alternance"},
            )
        except Exception:  # noqa: BLE001 - une offre malformée est ignorée
            return None

    @staticmethod
    def _filtre_mots_cles(offre: Offre, rome_codes: Any, tokens: list[str]) -> bool:
        if not tokens:
            return True
        codes = " ".join(_aplatir_codes(rome_codes))
        texte = normaliser(f"{offre.titre} {offre.description} {codes}")
        return any(token in texte for token in tokens)

    # ------------------------------------------------------------------
    # Jooble
    # ------------------------------------------------------------------

    def _reserver_appel_jooble(self) -> bool:
        """Réserve un appel HTTP Jooble si le plafond quotidien UTC n'est pas atteint."""
        aujourd_hui = datetime.now(UTC).date()
        with self._lock:
            if self._jour_jooble != aujourd_hui:
                self._jour_jooble = aujourd_hui
                self._appels_jooble_jour = 0
            if self._appels_jooble_jour >= self.max_appels_jooble_jour:
                return False
            self._appels_jooble_jour += 1
            return True

    def _chercher_jooble(
        self, requete: str, contrat: str, ville: str, limite: int
    ) -> list[Offre] | None:
        offres, erreur = self._chercher_jooble_detail(requete, contrat, ville, limite)
        if erreur:
            return None
        return offres

    def _chercher_jooble_detail(
        self, requete: str, contrat: str, ville: str, limite: int
    ) -> tuple[list[Offre], str]:
        cle_api = getattr(self.settings, "jooble_api_key", "") or ""
        if not cle_api:
            return [], "clé API absente"
        if not self._reserver_appel_jooble():
            return [], "quota quotidien Jooble atteint (100 appels/jour)"
        try:
            source = JoobleSource(self.settings)
            offres = source.search(requete, location=ville, page=1, timeout=self.timeout)
        except httpx.TimeoutException:
            return [], "délai d'attente dépassé (timeout)"
        except httpx.HTTPStatusError as exc:
            status = int(
                getattr(getattr(exc, "response", None), "status_code", 0) or 0
            )
            if status in (401, 403):
                return [], (
                    f"accès refusé (HTTP {status}) : clé Jooble invalide ou non autorisée"
                )
            if status == 429:
                return [], "limite d'appels atteinte (HTTP 429)"
            if status >= 500:
                return [], f"service Jooble indisponible (HTTP {status})"
            if status:
                return [], f"erreur HTTP {status}"
            return [], "erreur HTTP Jooble"
        except httpx.RequestError:
            return [], "erreur réseau"
        except (json.JSONDecodeError, ValueError):
            return [], "réponse JSON invalide"
        except (AttributeError, TypeError):
            return [], "réponse invalide"
        except Exception as exc:  # noqa: BLE001 - jamais le message brut (URL avec clé)
            return [], f"erreur inattendue ({type(exc).__name__})"
        resultats: list[Offre] = []
        for offre in offres:
            contrat_offre = normaliser(inferer_contrat(offre))
            if contrat == "stage" and contrat_offre != "stage":
                continue
            if contrat == "alternance" and contrat_offre != "alternance":
                continue
            if contrat == "stage_ou_alternance" and contrat_offre not in ("stage", "alternance"):
                continue
            if ville:
                ville_normalisee = normaliser(ville)
                if _est_idf(ville_normalisee):
                    if score_lieu(offre.ville) != 1.0:
                        continue
                elif ville_normalisee not in normaliser(offre.ville):
                    continue
            resultats.append(offre.model_copy(update={"url": url_sure(offre.url)}))
            if len(resultats) >= limite:
                break
        return resultats, ""


_live_lock = threading.Lock()
_live_instance: RechercheOffresLive | None = None


def obtenir_recherche_live(settings: Settings | None = None) -> RechercheOffresLive | None:
    """Singleton module, uniquement si les clés/critères live sont configurés."""
    global _live_instance
    with _live_lock:
        if _live_instance is not None:
            return _live_instance
        instance = RechercheOffresLive.depuis_env(settings)
        if instance is not None:
            _live_instance = instance
        return instance


def reinitialiser_recherche_live() -> None:
    """Reset du singleton (tests)."""
    global _live_instance
    with _live_lock:
        _live_instance = None
