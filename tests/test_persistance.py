from __future__ import annotations

import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from src.api import persistance, server


@pytest.fixture(autouse=True)
def _env_isole(monkeypatch: pytest.MonkeyPatch) -> None:
    for nom in (
        "JOBPILOT_UI_USER",
        "JOBPILOT_UI_PASSWORD",
        "JOBPILOT_SESSION_SECRET",
        "JOBPILOT_COOKIE_SECURE",
        "JOBPILOT_FRONTEND_DIST",
        "JOBPILOT_DB_PATH",
        "TURSO_DATABASE_URL",
        "TURSO_AUTH_TOKEN",
    ):
        monkeypatch.delenv(nom, raising=False)
    persistance.reinitialiser_magasin()
    yield
    persistance.reinitialiser_magasin()


def _conv(conv_id: str, titre: str | None = "Conv", messages: list[Any] | None = None) -> dict[str, Any]:
    conv: dict[str, Any] = {
        "id": conv_id,
        "titre": titre,
        "messages": messages if messages is not None else [{"role": "user", "content": "salut"}],
    }
    if titre is None:
        conv.pop("titre")
    return conv


def _horloge(monkeypatch: pytest.MonkeyPatch, valeurs: list[float]) -> None:
    suite = iter(valeurs)
    monkeypatch.setattr(persistance, "time", SimpleNamespace(time=lambda: next(suite)))


def test_crud_local_tri_mise_a_jour_fichier_et_suppression(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chemin = tmp_path / "nested" / "jobpilot.db"
    magasin = persistance.Magasin(chemin_local=chemin)
    assert magasin.backend() == "local"
    assert magasin.mode() == "local"
    assert magasin.persistant() is False
    assert magasin.lister() == []
    assert magasin.lire("c_1") is None

    _horloge(monkeypatch, [1000.0, 1001.0, 1002.0])
    t1 = magasin.enregistrer("c_1", _conv("c_1"), {"k": "v"})
    t2 = magasin.enregistrer("c_2", _conv("c_2", "Deux"))
    assert t1 == 1000.0
    assert t2 == 1001.0
    assert [item["id"] for item in magasin.lister()] == ["c_2", "c_1"]

    t3 = magasin.enregistrer(
        "c_1",
        _conv("c_1", "Titre modifie", [{"role": "assistant", "content": "ok"}]),
        {"autre": 2},
    )
    assert t3 == 1002.0
    items = magasin.lister()
    assert [item["id"] for item in items] == ["c_1", "c_2"]
    assert items[0]["titre"] == "Titre modifie"
    assert items[0]["metas"] == {"autre": 2}
    assert items[0]["conversation"]["messages"] == [{"role": "assistant", "content": "ok"}]

    lu = magasin.lire("c_2")
    assert lu is not None
    assert lu["titre"] == "Deux"
    assert lu["metas"] == {}
    assert lu["conversation"]["id"] == "c_2"
    assert lu["updated_at"] == 1001.0

    assert magasin.supprimer("c_2") is True
    assert magasin.supprimer("c_2") is False
    assert magasin.lire("c_2") is None

    autre = persistance.Magasin(chemin_local=chemin)
    relu = autre.lire("c_1")
    assert relu is not None
    assert relu["titre"] == "Titre modifie"
    assert relu["metas"] == {"autre": 2}
    assert chemin.is_file()


def test_obtenir_magasin_respecte_env_chemin_local(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chemin = tmp_path / "env.db"
    monkeypatch.setenv("JOBPILOT_DB_PATH", str(chemin))
    magasin = persistance.obtenir_magasin()
    assert magasin.backend() == "local"
    magasin.enregistrer("c_env", _conv("c_env"))
    assert chemin.is_file()
    assert persistance.obtenir_magasin().lire("c_env") is not None
    reinitialise = magasin
    persistance.reinitialiser_magasin()
    assert persistance.obtenir_magasin() is not reinitialise


def test_titre_par_defaut_et_metas_par_defaut(tmp_path: Path) -> None:
    magasin = persistance.Magasin(chemin_local=tmp_path / "db.sqlite")
    magasin.enregistrer("c_defaut", {"id": "c_defaut", "messages": []}, None)
    lu = magasin.lire("c_defaut")
    assert lu is not None
    assert lu["titre"] == "Nouvelle conversation"
    assert lu["metas"] == {}


def test_validation_id_et_payload(tmp_path: Path) -> None:
    magasin = persistance.Magasin(chemin_local=tmp_path / "db.sqlite")
    for mauvais in ("", "a" * 81, "a/b", "a b", "../evasion", "c.1"):
        with pytest.raises(ValueError):
            magasin.enregistrer(mauvais, _conv(mauvais))
        with pytest.raises(ValueError):
            magasin.lire(mauvais)
        with pytest.raises(ValueError):
            magasin.supprimer(mauvais)

    with pytest.raises(ValueError):
        magasin.enregistrer("c_ok", ["pas", "un", "dict"])  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        magasin.enregistrer("c_ok", _conv("c_autre"))
    with pytest.raises(ValueError):
        magasin.enregistrer("c_ok", {"id": "c_ok", "titre": "x", "messages": "non"})
    with pytest.raises(ValueError):
        magasin.enregistrer("c_ok", {"id": "c_ok", "titre": 12, "messages": []})
    with pytest.raises(ValueError):
        magasin.enregistrer("c_ok", _conv("c_ok"), ["metas"])  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        magasin.enregistrer("c_ok", {**_conv("c_ok"), "objet": object()})

    gros = {**_conv("c_gros"), "extra": "x" * (persistance.TAILLE_MAX_PAYLOAD + 10)}
    with pytest.raises(persistance.PayloadTropGrand):
        magasin.enregistrer("c_gros", gros)
    assert isinstance(persistance.PayloadTropGrand("x"), ValueError)
    assert magasin.lister() == []


def test_normalisation_url_turso() -> None:
    assert (
        persistance.normaliser_url_turso("libsql://x-y.turso.io")
        == "https://x-y.turso.io/v2/pipeline"
    )
    assert (
        persistance.normaliser_url_turso("turso://x-y.turso.io/")
        == "https://x-y.turso.io/v2/pipeline"
    )
    assert (
        persistance.normaliser_url_turso("https://x-y.turso.io/v2/pipeline")
        == "https://x-y.turso.io/v2/pipeline"
    )
    assert (
        persistance.normaliser_url_turso("https://x-y.turso.io/")
        == "https://x-y.turso.io/v2/pipeline"
    )


def _mock_turso() -> tuple[Any, dict[str, dict[str, str]]]:
    etat: dict[str, dict[str, str]] = {}
    appels: dict[str, Any] = {"create": 0, "urls": [], "auth": [], "corps": []}
    cols = [
        {"name": "id"},
        {"name": "titre"},
        {"name": "payload"},
        {"name": "updated_at"},
    ]

    def cellules(ligne: dict[str, str]) -> list[dict[str, Any]]:
        return [
            {"type": "text", "value": ligne["id"]},
            {"type": "text", "value": ligne["titre"]},
            {"type": "text", "value": ligne["payload"]},
            {"type": "float", "value": str(ligne["updated_at"])},
        ]

    def reponse(cols_resp: list[dict[str, Any]], rows: list[list[dict[str, Any]]], affected: int = 0) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "type": "ok",
                        "response": {
                            "type": "execute",
                            "result": {
                                "cols": cols_resp,
                                "rows": rows,
                                "affected_row_count": affected,
                            },
                        },
                    },
                    {"type": "ok", "response": {"type": "close"}},
                ]
            },
        )

    def handler(request: httpx.Request) -> httpx.Response:
        appels["urls"].append(str(request.url))
        appels["auth"].append(request.headers.get("authorization"))
        corps = json.loads(request.content.decode("utf-8"))
        appels["corps"].append(corps)
        assert corps["requests"][-1] == {"type": "close"}
        execute = corps["requests"][0]
        assert execute["type"] == "execute"
        stmt = execute["stmt"]
        assert stmt["named_args"] == []
        sql = stmt["sql"]
        args = stmt["args"]
        for arg in args:
            assert arg["type"] == "text"
        valeurs = [arg["value"] for arg in args]
        if sql.startswith("CREATE TABLE"):
            appels["create"] += 1
            return reponse([], [])
        if sql.startswith("SELECT") and "WHERE id" in sql:
            ligne = etat.get(valeurs[0])
            return reponse(cols, [cellules(ligne)] if ligne else [])
        if sql.startswith("SELECT"):
            tri = sorted(etat.values(), key=lambda item: float(item["updated_at"]), reverse=True)
            return reponse(cols, [cellules(ligne) for ligne in tri])
        if sql.startswith("INSERT"):
            etat[valeurs[0]] = {
                "id": valeurs[0],
                "titre": valeurs[1],
                "payload": valeurs[2],
                "updated_at": valeurs[3],
            }
            return reponse([], [], 1)
        if sql.startswith("DELETE"):
            supprime = etat.pop(valeurs[0], None)
            return reponse([], [], 1 if supprime else 0)
        raise AssertionError(f"SQL inattendue : {sql}")

    return handler, etat, appels


def test_client_turso_injection_requete_hrana_et_crud(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler, _etat, appels = _mock_turso()
    magasin = persistance.Magasin(
        turso_database_url="libsql://x-y.turso.io",
        turso_auth_token="tok-secret",
        transport=httpx.MockTransport(handler),
    )
    assert magasin.backend() == "turso"
    assert magasin.mode() == "turso"
    assert magasin.persistant() is True

    assert magasin.lister() == []
    assert appels["create"] == 1
    assert magasin.lister() == []
    assert appels["create"] == 1
    assert appels["urls"][0] == "https://x-y.turso.io/v2/pipeline"
    assert appels["auth"][0] == "Bearer tok-secret"
    premier_corps = appels["corps"][0]
    assert premier_corps["requests"][0]["stmt"]["named_args"] == []
    assert premier_corps["requests"][1] == {"type": "close"}

    _horloge(monkeypatch, [2000.0, 2001.0])
    assert magasin.enregistrer("c_t", _conv("c_t", "Turso"), {"m": 1}) == 2000.0
    lu = magasin.lire("c_t")
    assert lu is not None
    assert lu["titre"] == "Turso"
    assert lu["conversation"]["id"] == "c_t"
    assert lu["metas"] == {"m": 1}
    assert lu["updated_at"] == 2000.0

    magasin.enregistrer("c_t", _conv("c_t", "Maj"), {"m": 2})
    assert magasin.lire("c_t")["titre"] == "Maj"
    assert magasin.lire("c_t")["metas"] == {"m": 2}

    assert [item["id"] for item in magasin.lister()] == ["c_t"]
    assert magasin.supprimer("c_t") is True
    assert magasin.supprimer("c_t") is False
    assert magasin.lire("c_t") is None
    assert magasin.lister() == []

    insert = [c for c in appels["corps"] if c["requests"][0]["stmt"]["sql"].startswith("INSERT")]
    assert insert
    args = insert[0]["requests"][0]["stmt"]["args"]
    assert [arg["type"] for arg in args] == ["text", "text", "text", "text"]


def test_client_turso_table_creee_une_fois_thread_safe() -> None:
    handler, _etat, appels = _mock_turso()
    magasin = persistance.Magasin(
        turso_database_url="https://x-y.turso.io",
        turso_auth_token="tok-secret",
        transport=httpx.MockTransport(handler),
    )
    barriere = threading.Barrier(4)

    def lister() -> None:
        barriere.wait(timeout=5)
        magasin.lister()

    fils = [threading.Thread(target=lister) for _ in range(4)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(timeout=10)
        assert not fil.is_alive()
    assert appels["create"] == 1


def test_client_turso_parse_cellules_integer_null_et_text() -> None:
    results = [
        {
            "type": "ok",
            "response": {
                "result": {
                    "cols": [
                        {"name": "id"},
                        {"name": "updated_at"},
                        {"name": "payload"},
                        {"name": "titre"},
                    ],
                    "rows": [
                        [
                            {"type": "text", "value": "c_1"},
                            {"type": "integer", "value": "42"},
                            {"type": "null"},
                            {"type": "text", "value": "Titre"},
                        ]
                    ],
                    "affected_row_count": 1,
                }
            },
        }
    ]
    lignes, affectees = persistance._parser_execution(results)
    assert affectees == 1
    assert lignes == [
        {"id": "c_1", "updated_at": 42, "payload": None, "titre": "Titre"}
    ]
    item = persistance._ligne_vers_item(lignes[0])
    assert item["id"] == "c_1"
    assert item["updated_at"] == 42.0
    assert item["conversation"] == {}
    assert item["metas"] == {}


def test_client_turso_erreurs_sans_fuite_de_token() -> None:
    token = "tok-tres-secret"

    def magasin_avec(handler: Any) -> persistance.Magasin:
        return persistance.Magasin(
            turso_database_url="libsql://x-y.turso.io",
            turso_auth_token=token,
            transport=httpx.MockTransport(handler),
        )

    cas_http = [
        lambda request: httpx.Response(401, json={"error": "unauthorized"}),
        lambda request: httpx.Response(500, text="boom"),
    ]
    for handler in cas_http:
        with pytest.raises(persistance.PersistanceIndisponible) as exc:
            magasin_avec(handler).lister()
        assert token not in str(exc.value)

    def reseau(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connexion refusee")

    with pytest.raises(persistance.PersistanceIndisponible) as exc:
        magasin_avec(reseau).lister()
    assert token not in str(exc.value)

    def pas_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="pas du json")

    with pytest.raises(persistance.PersistanceIndisponible) as exc:
        magasin_avec(pas_json).lister()
    assert token not in str(exc.value)

    def resultats_absents(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"foo": "bar"})

    with pytest.raises(persistance.PersistanceIndisponible):
        magasin_avec(resultats_absents).lister()

    def resultat_erreur(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [{"type": "error", "error": {"message": "x"}}]})

    with pytest.raises(persistance.PersistanceIndisponible):
        magasin_avec(resultat_erreur).lister()

    def resultat_invalide(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"results": [{"type": "ok", "response": {"result": {"cols": "x", "rows": "y"}}}]},
        )

    with pytest.raises(persistance.PersistanceIndisponible):
        magasin_avec(resultat_invalide).lister()


def test_api_conversations_crud_et_liste_partagee(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JOBPILOT_DB_PATH", str(tmp_path / "ui.db"))
    client1 = TestClient(server.create_app())
    client2 = TestClient(server.create_app())

    vide = client1.get("/api/conversations")
    assert vide.status_code == 200
    assert vide.json() == {"backend": "local", "persistant": False, "conversations": []}

    conversation = _conv("c_api", "Premiere", [{"role": "user", "content": "bonjour"}])
    enregistre = client1.put(
        "/api/conversations/c_api",
        json={"conversation": conversation, "metas": {"source": "test"}},
    )
    assert enregistre.status_code == 200
    corps = enregistre.json()
    assert corps["ok"] is True
    assert corps["id"] == "c_api"
    assert isinstance(corps["updated_at"], float)

    maj = client2.put(
        "/api/conversations/c_api",
        json={
            "conversation": _conv("c_api", "Deuxieme", [{"role": "assistant", "content": "ok"}]),
            "metas": {"source": "client2"},
        },
    )
    assert maj.status_code == 200
    assert maj.json()["updated_at"] >= corps["updated_at"]

    liste = client2.get("/api/conversations")
    assert liste.status_code == 200
    donnees = liste.json()
    assert donnees["backend"] == "local"
    assert donnees["persistant"] is False
    assert len(donnees["conversations"]) == 1
    item = donnees["conversations"][0]
    assert item["id"] == "c_api"
    assert item["titre"] == "Deuxieme"
    assert item["metas"] == {"source": "client2"}
    assert item["conversation"]["messages"] == [{"role": "assistant", "content": "ok"}]

    vue_client1 = client1.get("/api/conversations").json()
    assert vue_client1["conversations"] == donnees["conversations"]

    supprime = client1.delete("/api/conversations/c_api")
    assert supprime.status_code == 200
    assert supprime.json() == {"ok": True}
    assert client2.delete("/api/conversations/c_api").json() == {"ok": True}
    assert client2.get("/api/conversations").json()["conversations"] == []


def test_api_conversations_validation_erreurs_400_413(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JOBPILOT_DB_PATH", str(tmp_path / "ui.db"))
    client = TestClient(server.create_app())

    invalide = client.put(
        "/api/conversations/id%20invalide",
        json={"conversation": _conv("id invalide"), "metas": {}},
    )
    assert invalide.status_code == 400
    assert invalide.json()["detail"]

    inconnu = client.put(
        "/api/conversations/c_ok",
        json={"conversation": _conv("c_autre"), "metas": {}},
    )
    assert inconnu.status_code == 400

    gros = {**_conv("c_gros"), "extra": "x" * (persistance.TAILLE_MAX_PAYLOAD + 10)}
    trop_gros = client.put(
        "/api/conversations/c_gros",
        json={"conversation": gros, "metas": {}},
    )
    assert trop_gros.status_code == 413
    assert "volumineuse" in trop_gros.json()["detail"]

    assert client.delete("/api/conversations/id%20invalide").status_code == 400
    assert client.get("/api/conversations").json()["conversations"] == []


def test_api_conversations_503_si_persistance_indisponible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MagasinEnPanne:
        def backend(self) -> str:
            return "turso"

        def persistant(self) -> bool:
            return True

        def lister(self) -> list[Any]:
            raise persistance.PersistanceIndisponible("Service de persistance indisponible")

        def enregistrer(self, *args: Any, **kwargs: Any) -> float:
            raise persistance.PersistanceIndisponible("Service de persistance indisponible")

        def supprimer(self, *args: Any, **kwargs: Any) -> bool:
            raise persistance.PersistanceIndisponible("Service de persistance indisponible")

    faux = MagasinEnPanne()
    monkeypatch.setattr(persistance, "obtenir_magasin", lambda: faux)
    client = TestClient(server.create_app())

    liste = client.get("/api/conversations")
    assert liste.status_code == 503
    assert liste.json() == {"detail": "Service de persistance indisponible"}

    enregistre = client.put(
        "/api/conversations/c_503",
        json={"conversation": _conv("c_503"), "metas": {}},
    )
    assert enregistre.status_code == 503
    assert enregistre.json() == {"detail": "Service de persistance indisponible"}

    supprime = client.delete("/api/conversations/c_503")
    assert supprime.status_code == 503
    assert supprime.json() == {"detail": "Service de persistance indisponible"}


def test_api_conversations_protegees_par_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JOBPILOT_DB_PATH", str(tmp_path / "ui.db"))
    monkeypatch.setenv("JOBPILOT_UI_USER", "alice")
    monkeypatch.setenv("JOBPILOT_UI_PASSWORD", "secret")
    client = TestClient(server.create_app())

    assert client.get("/api/conversations").status_code == 401
    assert client.put(
        "/api/conversations/c_auth", json={"conversation": _conv("c_auth"), "metas": {}}
    ).status_code == 401
    assert client.delete("/api/conversations/c_auth").status_code == 401

    assert client.post("/api/login", json={"username": "alice", "password": "secret"}).status_code == 200
    assert client.get("/api/conversations").status_code == 200
    enregistre = client.put(
        "/api/conversations/c_auth", json={"conversation": _conv("c_auth"), "metas": {}}
    )
    assert enregistre.status_code == 200
    assert len(client.get("/api/conversations").json()["conversations"]) == 1
    assert client.delete("/api/conversations/c_auth").json() == {"ok": True}
