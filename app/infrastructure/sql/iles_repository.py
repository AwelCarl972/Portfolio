"""Adaptateur DuckDB des pages Martinique et Réunion-Martinique (ventes DVF, commande publique DECP, SIRENE)."""
from pathlib import Path

from app.domain import iles
from app.domain.btp import FAMILLES, HORS_NORME, TRANCHES, TYPES_ACHETEUR

from .repository import Database, _load_queries
from .territory_repository import _lead_comments

_DIR = Path(__file__).parent
_SCHEMA = "iles_schema.sql"
FICHIERS = ["dvf_972", "dvf_974", "communes_972", "communes_974", "loyers_iles", "decp_arrete2019_972", "decp_arrete2022_972",
            "sirene_decp_972", "decp_arrete2019", "decp_arrete2022", "sirene_decp"]


class DuckIlesRepository:
    def __init__(self, db: Database, raw_dir: Path):
        self.db, self.raw_dir = db, raw_dir
        self._ok = False

    def load(self) -> bool:
        """(Re)construit les tables il_* depuis les CSV. False s'ils n'ont pas été téléchargés."""
        if not all(p.exists() for p in self._fichiers()):
            return False
        self._table("il_ile (ile VARCHAR, dep VARCHAR, ordre INT)", [(n, d, i) for i, (n, d) in enumerate(iles.ILES)])
        self._table("il_zone (ile VARCHAR, code_insee VARCHAR, zone VARCHAR, ordre INT)",
                    [(ile, c, z, i) for ile, zones in iles.ZONES.items() for i, (z, codes) in enumerate(zones) for c in codes])
        self._table("il_famille (famille VARCHAR, libelle VARCHAR, ordre INT)", [(f, l, i) for i, (f, l, _) in enumerate(FAMILLES)])
        self._table("il_famille_cpv (prefixe VARCHAR, famille VARCHAR)", [(p, f) for f, _, ps in FAMILLES for p in ps])
        bornes = [0.0] + [b for b, _ in TRANCHES[:-1]]
        self._table("il_tranche (borne_basse DOUBLE, borne_haute DOUBLE, libelle VARCHAR, ordre INT)",
                    [(bornes[i], b, l, i) for i, (b, l) in enumerate(TRANCHES)])
        self._table("il_type_acheteur (ile VARCHAR, prefixe VARCHAR, libelle VARCHAR, ordre INT)",
                    [(ile, p, iles.LIBELLES_ACHETEUR.get(ile, {}).get(l, l), i)
                     for ile, _ in iles.ILES for i, (ps, l) in enumerate(TYPES_ACHETEUR) for p in ps])
        sql = (_DIR / _SCHEMA).read_text(encoding="utf-8")
        for cle, val in {"raw": self.raw_dir.resolve().as_posix(), "hors_norme": HORS_NORME,
                         "surface_min": iles.SURFACE_MIN, "surface_max": iles.SURFACE_MAX,
                         "prix_m2_min": iles.PRIX_M2_MIN, "prix_m2_max": iles.PRIX_M2_MAX}.items():
            sql = sql.replace("{" + cle + "}", str(val))
        self.db.execute(sql)
        self._ok = True
        return True

    def _table(self, definition: str, rows: list[tuple]) -> None:
        self.db.execute(f"CREATE OR REPLACE TABLE {definition}")
        self.db.many(f"INSERT INTO {definition.split()[0]} VALUES ({', '.join('?' * len(rows[0]))})", rows)

    def _fichiers(self) -> list[Path]:
        return [self.raw_dir / f"{f}.csv" for f in FICHIERS]

    def available(self) -> bool:
        return self._ok

    def query(self, name: str) -> list[dict]:
        return self.db.rows(self.db.q[name])

    def sql(self, queries: str) -> dict[str, dict]:
        """Chaque étape de chargement et chaque requête du fichier donné, avec sa description (boutons « SQL »)."""
        out = {}
        for chunk in (_DIR / _SCHEMA).read_text(encoding="utf-8").split(";\n\n"):
            body = chunk.split("\n\n")[-1]
            if "CREATE OR REPLACE TABLE" not in body:
                continue
            desc, code = _lead_comments(body)
            name = code.split("CREATE OR REPLACE TABLE ", 1)[1].split()[0]
            out[name] = {"description": desc, "sql": code.rstrip().rstrip(";") + ";", "etape": True}
        for name, sql in _load_queries(queries).items():
            desc, code = _lead_comments(sql)
            out[name] = {"description": desc, "sql": code, "etape": False}
        return out

    def sources(self) -> list[dict]:
        out = []
        for p in self._fichiers():
            n = self.db.rows(f"SELECT count(*) AS n FROM read_csv('{p.resolve().as_posix()}', all_varchar = true)")[0]["n"]
            out.append({"fichier": p.name, "ko": round(p.stat().st_size / 1024), "lignes": n})
        return out
