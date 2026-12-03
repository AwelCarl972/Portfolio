"""Cas d'usage : la page La Réunion - Martinique, les deux îles calculées avec les mêmes règles (aucun SQL, aucun HTML)."""
from app.domain.btp import FAMILLES, TRANCHES
from app.domain.iles import ILES, LOYER_SEGMENTS, PIECES
from app.domain.ports import EnergieRepository, IlesRepository

_REQUETES = ["cp_immo_an", "cp_zones", "cp_communes", "cp_taille", "cp_acheteurs", "cp_concurrence",
             "cp_familles", "cp_loyers", "cp_loyers_zones", "cp_loyers_communes"]


class ComparatifShowcase:
    def __init__(self, repo: IlesRepository, energie: EnergieRepository | None = None):
        self.repo, self.energie = repo, energie

    def available(self) -> bool:
        return self.repo.available()

    def page(self) -> dict:
        par_ile = lambda q: {r["ile"]: r for r in self.repo.query(q)}
        electricite, sql_electricite = self._electricite()
        return {"portrait": par_ile("cp_portrait"), "immo": par_ile("cp_immo"), "commande": par_ile("cp_commande"),
                "rendement": par_ile("cp_rendement"), **self._loyers(), **electricite,
                **{q: self.repo.query(q) for q in _REQUETES},
                "iles": [n for n, _ in ILES], "tranches": [l for _, l in TRANCHES], "familles": [l for _, l, _ in FAMILLES],
                "pieces": [l for _, l in PIECES],
                "segments": [{"code": c, "libelle": l, "surface": s} for c, l, s in LOYER_SEGMENTS],
                "sql": self.repo.sql("comparatif_queries.sql") | sql_electricite}

    def _loyers(self) -> dict:
        """Loyers par île puis par bien de référence : loyers["Martinique"]["mai"]."""
        loyers: dict = {}
        for r in self.repo.query("cp_loyers"):
            loyers.setdefault(r["ile"], {})[r["segment"]] = r
        return {"loyers": loyers}

    def _electricite(self) -> tuple[dict, dict]:
        """Électricité des deux îles (open data EDF), et ses requêtes. Sans les données, l'onglet est masqué."""
        if not (self.energie and self.energie.available()):
            return {"electricite": None}, {}
        en_iles = self.energie.query("en_iles")
        sql = self.energie.sql()
        return ({"electricite": {r["ile"]: r for r in en_iles}, "en_iles": en_iles,
                 "en_iles_part": self.energie.query("en_iles_part")},
                {q: sql[q] for q in ("en_iles", "en_iles_part")})
