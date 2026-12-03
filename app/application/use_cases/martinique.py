"""Cas d'usage : la page Martinique (aucun SQL ici, aucun HTML)."""
from app.domain.btp import FAMILLES, TRANCHES
from app.domain.iles import INTERCOS, PIECES
from app.domain.ports import IlesRepository

_REQUETES = ["mq_immo_an", "mq_immo_interco", "mq_immo_communes", "mq_immo_taille", "mq_par_an", "mq_familles",
             "mq_acheteurs_type", "mq_top_acheteurs", "mq_concurrence", "mq_top_titulaires", "mq_taille",
             "mq_hors_norme_q", "mq_qualite"]


class MartiniqueShowcase:
    def __init__(self, repo: IlesRepository):
        self.repo = repo

    def available(self) -> bool:
        return self.repo.available()

    def page(self) -> dict:
        kpis = {r["ile"]: r for r in self.repo.query("mq_kpis")}  # La Réunion, calculée pareil, sert de point de comparaison
        return {"immo": self.repo.query("mq_immo_kpis")[0], "kpis": kpis["Martinique"], "reunion": kpis.get("La Réunion"),
                **{q: self.repo.query(q) for q in _REQUETES},
                "tranches": [l for _, l in TRANCHES], "familles": [l for _, l, _ in FAMILLES],
                "intercos": [l for _, l, _ in INTERCOS], "pieces": [l for _, l in PIECES],
                "sql": self.repo.sql("martinique_queries.sql"),
                "sources": [f for f in self.repo.sources() if "972" in f["fichier"]]}
