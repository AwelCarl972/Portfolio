"""Adaptateur DuckDB des pages Électricité de La Réunion et de la Martinique (open data EDF)."""
import csv
from pathlib import Path

from app.domain.energie import COMMUNES, FILIERES, FILIERES_HORAIRES_ILE, HAUTS, SAISONS_ILE
from app.domain.iles import interco
from app.domain.territory import MICRO_REGIONS

from .repository import Database, _load_queries
from .territory_repository import _lead_comments

_DIR = Path(__file__).parent
_SCHEMA = "energie_schema.sql"
_QUERIES = "energie_queries.sql"
FICHIERS = ["edf_horaire", "edf_annuel", "edf_co2", "edf_conso",
            "edf_horaire_972", "edf_annuel_972", "edf_co2_972", "edf_conso_972", "communes_972"]


class DuckEnergieRepository:
    def __init__(self, db: Database, raw_dir: Path):
        self.db, self.raw_dir = db, raw_dir
        self._ok = False

    def load(self) -> bool:
        """(Re)construit les tables en_* depuis les CSV d'EDF. False s'ils n'ont pas été téléchargés."""
        if not all(p.exists() for p in self._fichiers()):
            return False
        self.db.execute("CREATE OR REPLACE TABLE en_filiere (filiere VARCHAR, libelle VARCHAR, renouvelable BOOLEAN, ordre INT)")
        self.db.many("INSERT INTO en_filiere VALUES (?, ?, ?, ?)", [(c, l, r, i) for i, (c, l, r) in enumerate(FILIERES)])
        self.db.execute("CREATE OR REPLACE TABLE en_filiere_h (ile VARCHAR, colonne VARCHAR, libelle VARCHAR, ordre INT)")
        self.db.many("INSERT INTO en_filiere_h VALUES (?, ?, ?, ?)",
                     [(ile, c, l, i) for ile, fs in FILIERES_HORAIRES_ILE.items() for i, (c, l) in enumerate(fs)])
        self.db.execute("CREATE OR REPLACE TABLE en_saison (ile VARCHAR, saison VARCHAR, libelle VARCHAR, mois INT)")
        self.db.many("INSERT INTO en_saison VALUES (?, ?, ?, ?)",
                     [(ile, s, l, m) for ile, ss in SAISONS_ILE.items() for s, (l, mois) in ss.items() for m in mois])
        # Communes : noms officiels écrits dans le domaine pour La Réunion, lus dans l'API Découpage pour la Martinique
        with open(self.raw_dir / "communes_972.csv", encoding="utf-8", newline="") as f:
            martinique = [(r["code"], r["nom"]) for r in csv.DictReader(f)]
        self.db.execute("CREATE OR REPLACE TABLE en_commune (ile VARCHAR, code_insee VARCHAR, nom VARCHAR, hauts BOOLEAN, region VARCHAR)")
        self.db.many("INSERT INTO en_commune VALUES (?, ?, ?, ?, ?)",
                     [("La Réunion", c, n, c in HAUTS, MICRO_REGIONS[c]) for c, n in COMMUNES.items()]
                     + [("Martinique", c, n, False, interco(c)) for c, n in martinique])
        sql = (_DIR / _SCHEMA).read_text(encoding="utf-8")
        self.db.execute(sql.replace("{raw}", self.raw_dir.resolve().as_posix()))
        self._ok = True
        return True

    def _fichiers(self) -> list[Path]:
        return [self.raw_dir / f"{f}.csv" for f in FICHIERS]

    def available(self) -> bool:
        return self._ok

    def query(self, name: str, ile: str = "La Réunion") -> list[dict]:
        sql = self.db.q[name]
        return self.db.rows(sql, {"ile": ile} if "$ile" in sql else {})

    def sql(self) -> dict[str, dict]:
        """Chaque requête et chaque étape de chargement, avec sa description (boutons « SQL » et section Données)."""
        out = {}
        for chunk in (_DIR / _SCHEMA).read_text(encoding="utf-8").split(";\n\n"):
            body = chunk.split("\n\n")[-1]
            if "CREATE OR REPLACE TABLE" not in body:
                continue
            desc, code = _lead_comments(body)
            name = code.split("CREATE OR REPLACE TABLE ", 1)[1].split()[0]
            out[name] = {"description": desc, "sql": code.rstrip().rstrip(";") + ";", "etape": True}
        for name, sql in _load_queries(_QUERIES).items():
            desc, code = _lead_comments(sql)
            out[name] = {"description": desc, "sql": code, "etape": False}
        return out

    def sources(self) -> list[dict]:
        out = []
        for p in self._fichiers():
            n = self.db.rows(f"SELECT count(*) AS n FROM read_csv('{p.resolve().as_posix()}', all_varchar = true)")[0]["n"]
            out.append({"fichier": p.name, "ko": round(p.stat().st_size / 1024), "lignes": n})
        return out
