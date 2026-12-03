"""Cas d'usage : les pages Électricité de La Réunion et de la Martinique (aucun SQL ici, aucun HTML)."""
from app.domain.energie import FILIERES, FILIERES_HORAIRES_ILE, SAISONS_ILE
from app.domain.ports import EnergieRepository

_REQUETES = ["en_mix", "en_part_q", "en_co2_q", "en_journee", "en_saisons", "en_pointe", "en_communes",
             "en_secteurs", "en_qualite"]


class EnergieShowcase:
    def __init__(self, repo: EnergieRepository, ile: str = "La Réunion"):
        self.repo, self.ile = repo, ile

    def available(self) -> bool:
        return self.repo.available()

    def page(self) -> dict:
        data = {q: self.repo.query(q, self.ile) for q in _REQUETES}
        for r in data["en_pointe"]:  # une date n'est pas sérialisable en JSON : on la rend lisible ici
            r["heure_pointe"] = r["heure_pointe"].strftime("%d/%m à %H h")
        ecart = next(r["valeur"] for r in data["en_qualite"] if "bilan annuel" in r["etape"])
        # listes et non dicts : tojson trie les clés, et l'ordre d'empilement compte
        ecart_saisons = max(r["chaude_mw"] - r["fraiche_mw"] for r in data["en_saisons"])  # à l'heure où il est le plus grand
        return {"ile": self.ile, "kpis": self.repo.query("en_kpis", self.ile)[0], **data, "ecart_horaire_pct": ecart,
                "ecart_saisons_mw": ecart_saisons,
                "filieres": [{"filiere": c, "libelle": l, "renouvelable": r} for c, l, r in FILIERES],
                "filieres_h": [l for _, l in FILIERES_HORAIRES_ILE[self.ile]],
                "saisons": [SAISONS_ILE[self.ile][s][0] for s in ("chaude", "fraiche")],
                "iles": self.repo.query("en_iles"), "iles_part": self.repo.query("en_iles_part"),
                "sql": self.repo.sql(),
                "sources": [s for s in self.repo.sources()  # les fichiers d'EDF de cette île seulement
                            if s["fichier"].startswith("edf_") and ("_972" in s["fichier"]) == (self.ile == "Martinique")]}
