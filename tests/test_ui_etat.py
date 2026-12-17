from __future__ import annotations

import json
from types import SimpleNamespace

from src.ui import etat as E


class FakeClient:
    def __init__(self, reponse: str = "Résumé de la conversation.", echec: bool = False) -> None:
        self.reponse = reponse
        self.echec = echec
        self.appels: list = []

    def chat(self, messages, **kwargs):
        self.appels.append(messages)
        if self.echec:
            raise RuntimeError("API en panne")
        return SimpleNamespace(text=self.reponse)


def test_titre_auto_premier_message() -> None:
    etat = E.normaliser_etat(None)
    long_texte = "  Trouve   moi des offres de data scientist à Paris avec du Python et du SQL  "
    etat = E.ajouter_message(etat, "user", long_texte)
    titre = E.conversation_active(etat)["titre"]
    assert titre.startswith("Trouve moi des offres de data scientist")
    assert len(titre) <= E.LONGUEUR_TITRE + 1
    assert titre.endswith("…")
    assert "  " not in titre

    etat = E.ajouter_message(etat, "assistant", "Voici des offres.")
    etat = E.ajouter_message(etat, "user", "Autre question qui ne doit pas écraser le titre")
    assert E.conversation_active(etat)["titre"] == titre


def test_persistance_roundtrip_json() -> None:
    etat = E.normaliser_etat(None)
    etat = E.ajouter_message(etat, "user", "Bonjour")
    conv1_id = E.conversation_active(etat)["id"]
    etat = E.attacher_cv(etat, "cv.txt", "# CV\n\n## CV\n\nData analyst Python SQL")
    etat = E.maj_memoire(
        etat,
        [{"role": "user", "content": "Bonjour"}, {"role": "assistant", "content": "Salut"}],
        "résumé",
    )

    texte = json.dumps(etat, ensure_ascii=False)
    charge = json.loads(texte)
    reload = E.normaliser_etat(texte)
    assert reload == charge
    conv1 = reload["conversations"][conv1_id]
    assert conv1["cv"]["nom"] == "cv.txt"
    assert conv1["resume"] == "résumé"
    assert E.conversation_active(reload)["titre"] == "Bonjour"


def test_robustesse_json_invalide_et_anciennes_versions() -> None:
    for brut in [
        None,
        "",
        "pas du json",
        "[1, 2, 3]",
        {"conversations": "oups"},
        {"messages": [{"role": "user", "content": "ancienne version"}]},
        {"conversations": {"x": {"id": "x", "messages": "bad"}}, "active_id": "absent"},
    ]:
        etat = E.normaliser_etat(brut)
        assert isinstance(etat["conversations"], dict)
        assert etat["active_id"] in etat["conversations"]
        assert len(etat["conversations"]) >= 1
        conv = E.conversation_active(etat)
        assert conv["messages"] == [] or brut == {
            "conversations": {"x": {"id": "x", "messages": "bad"}},
            "active_id": "absent",
        }
        assert conv["cv"] is None
    assert E.conversation_active(E.normaliser_etat("pas du json"))["id"].startswith("c_")

    # Anciens ids séquentiels (c1, c2) toujours acceptés à la lecture.
    ancien = E.normaliser_etat(
        {
            "conversations": {"c1": {"id": "c1", "titre": "Ancienne"}},
            "active_id": "c1",
            "compteur": 1,
        }
    )
    assert E.conversation_active(ancien)["titre"] == "Ancienne"
    assert ancien["conversations"]["c1"]["id"] == "c1"


def test_memoire_fenetre_sans_fusion() -> None:
    memoire = []
    for i in range(4):
        memoire.append({"role": "user", "content": f"q{i}"})
        memoire.append({"role": "assistant", "content": f"r{i}"})
    memoire = memoire[:8]  # 8 messages + question = 9 <= 10
    client = FakeClient()
    historique, resume = E.preparer_tour(client, memoire, "ancien", "question courante")
    assert client.appels == []
    assert historique == memoire
    assert resume == "ancien"


def test_memoire_fusion_au_dela_de_10() -> None:
    memoire = []
    for i in range(5):
        memoire.append({"role": "user", "content": f"q{i}"})
        memoire.append({"role": "assistant", "content": f"r{i}"})
    assert len(memoire) == 10
    client = FakeClient("nouveau résumé")
    historique, resume = E.preparer_tour(client, memoire, "ancien", "question courante")
    assert len(client.appels) == 1
    assert resume == "nouveau résumé"
    assert len(historique) == 9
    assert historique[-1] == {"role": "assistant", "content": "r4"}
    assert all(m["content"] != "question courante" for m in historique)


def test_memoire_echec_fusion_ne_bloque_pas() -> None:
    memoire = []
    for i in range(5):
        memoire.append({"role": "user", "content": f"q{i}"})
        memoire.append({"role": "assistant", "content": f"r{i}"})
    client = FakeClient(echec=True)
    historique, resume = E.preparer_tour(client, memoire, "ancien", "question courante")
    assert len(client.appels) == 1
    assert historique == memoire
    assert resume == "ancien"


def test_isolation_cv_par_conversation() -> None:
    etat = E.normaliser_etat(
        {
            "conversations": {
                "c1": {"id": "c1", "titre": "Un"},
                "c2": {"id": "c2", "titre": "Deux"},
            },
            "active_id": "c1",
            "compteur": 2,
        }
    )
    etat = E.attacher_cv(etat, "mon_cv.txt", "# CV\n\n## CV\n\nData analyst Python SQL")
    assert etat["conversations"]["c1"]["cv"]["nom"] == "mon_cv.txt"
    assert etat["conversations"]["c2"]["cv"] is None

    etat = E.attacher_cv(etat, "a.txt", "# CV\n\n## CV\n\nTexte assez long pour un CV", "c2")
    assert etat["conversations"]["c1"]["cv"]["nom"] == "mon_cv.txt"
    assert etat["conversations"]["c2"]["cv"]["nom"] == "a.txt"
