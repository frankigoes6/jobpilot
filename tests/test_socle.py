from __future__ import annotations

from src.llm.cache import DiskCache
from src.schemas import Offre
from src.sources.jooble import JoobleSource


def offre(titre: str, entreprise: str, ville: str) -> Offre:
    return Offre(
        id="jooble:1",
        source="jooble",
        source_id="1",
        titre=titre,
        entreprise=entreprise,
        ville=ville,
    )


def test_cle_dedup_ignore_casse_accents_et_ponctuation() -> None:
    a = offre("Data Analyst (H/F)", "ISCOD", "Clichy, Hauts-de-Seine")
    b = offre("data analyst h/f", "ISCOD", "CLICHY, Hauts de Seine")
    assert a.cle_dedup() == b.cle_dedup()


def test_cle_dedup_distingue_les_villes() -> None:
    assert offre("Data", "X", "Paris").cle_dedup() != offre("Data", "X", "Lyon").cle_dedup()


def test_normalisation_jooble_nettoye_le_html() -> None:
    source = JoobleSource.__new__(JoobleSource)  # pas d'appel réseau
    offre_normalisee = source._normaliser(
        {
            "id": 42,
            "title": "Stage <b>Data</b>",
            "company": "ACME",
            "location": "Paris",
            "snippet": "Python &amp; SQL <b>obligatoire</b>",
            "link": "https://example.test/42",
        }
    )
    assert offre_normalisee.id == "jooble:42"
    assert offre_normalisee.titre == "Stage Data"
    assert offre_normalisee.description == "Python & SQL obligatoire"
    assert offre_normalisee.source == "jooble"


def test_cache_disque_aller_retour(tmp_path) -> None:
    cache = DiskCache(tmp_path / "cache")
    key = DiskCache.make_key({"prompt": "bonjour"})
    assert cache.get(key) is None
    cache.set(key, {"value": 42})
    assert cache.get(key) == {"value": 42}
