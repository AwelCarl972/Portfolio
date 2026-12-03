"""Ventes de logements à La Réunion et en Martinique (DVF géolocalisée, 2021-2025) pour la carte des prix au m².

Une ligne par vente d'un seul logement (maison ou appartement), avec ce qui l'accompagne : dépendance
(garage, parking, cave), surface de terrain, neuf ou ancien. Les ventes sont rattachées à leur commune et
à un hexagone d'environ 2 km de large ; les coordonnées et les adresses ne sont pas publiées.
Le résultat est un JSON en colonnes, lu par static/immo.js.

    python -m app.infrastructure.opendata.dvf_carte          # La Réunion (static/immo/ventes.json)
    python -m app.infrastructure.opendata.dvf_carte 972      # Martinique (static/immo/ventes-972.json)
"""
import csv
import io
import json
import math
import sys
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

RACINE = Path(__file__).resolve().parents[3]
ANNEES = range(2021, 2026)
URL = "https://files.data.gouv.fr/geo-dvf/latest/csv/{a}/departements/{dep}.csv.gz"
COMMUNES = "https://geo.api.gouv.fr/communes?codeDepartement={dep}&format=geojson&geometry=contour&fields=nom"
_AGENT = {"User-Agent": "opendata-fetch/1.0"}

# Carte des loyers 2025 (ANIL, ministère du Logement) : loyer d'annonce prédit en €/m², charges comprises,
# pour un bien de référence non meublé mis en location au 3e trimestre 2025
LOYERS = "https://static.data.gouv.fr/resources/carte-des-loyers-indicateurs-de-loyers-dannonce-par-commune-en-2025/"
LOYERS_FICHIERS = {  # segment : (fichier, surface du bien de référence en m²)
    "app": ("20251211-145010/pred-app-mef-dhup.csv", 52),
    "app12": ("20251211-144934/pred-app12-mef-dhup.csv", 37),
    "app3": ("20251211-144951/pred-app3-mef-dhup.csv", 72),
    "mai": ("20251211-145039/pred-mai-mef-dhup.csv", 92),
}



@dataclass(frozen=True)
class Ile:
    """Cadre de la carte d'une île. Projection équirectangulaire corrigée de la latitude (la même que la carte du
    réseau électrique de La Réunion), 900 pixels de large, hexagones de 1,15 km de rayon."""
    dep: str
    lon0: float
    lon1: float
    lat0: float  # bord nord
    lat1: float  # bord sud
    brut: Path
    sortie: Path

    @property
    def kx(self) -> float:
        return W / (self.lon1 - self.lon0)

    @property
    def ky(self) -> float:
        return self.kx / math.cos(math.radians((self.lat0 + self.lat1) / 2))

    @property
    def h(self) -> int:
        return round((self.lat0 - self.lat1) * self.ky)

    @property
    def hex(self) -> float:
        return 1.15 * self.kx / (111.32 * math.cos(math.radians((self.lat0 + self.lat1) / 2)))


W = 900
_STATIC = RACINE / "app" / "presentation" / "web" / "static" / "immo"
ILES = {
    "974": Ile("974", 55.20, 55.85, -20.855, -21.405, RACINE / "data" / "raw" / "dvf_geo", _STATIC / "ventes.json"),
    "972": Ile("972", -61.25, -60.80, 14.89, 14.38, RACINE / "data" / "raw" / "dvf_geo_972", _STATIC / "ventes-972.json"),
}

VENTES = """
WITH r AS (
    SELECT * FROM read_csv('{brut}/*.csv.gz', all_varchar = true)
    WHERE nature_mutation IN ('Vente', 'Vente en l''état futur d''achèvement')
),
mut AS (
    SELECT id_mutation,
        any_value(nature_mutation) <> 'Vente'                                       AS neuf,
        year(min(date_mutation::DATE))                                              AS annee,
        max(valeur_fonciere::DOUBLE)                                                AS prix,
        count(DISTINCT code_commune)                                                AS n_communes,
        any_value(code_commune)                                                     AS code_insee,
        count(DISTINCT CASE WHEN type_local IN ('Maison', 'Appartement')
              THEN concat_ws('|', id_parcelle, lot1_numero, type_local, surface_reelle_bati) END) AS n_logements,
        bool_or(type_local LIKE 'Local%')                                           AS local_pro,
        bool_or(type_local = 'Dépendance')                                          AS dependance,
        max(CASE WHEN type_local IN ('Maison', 'Appartement') THEN type_local END) AS type_local,
        max(CASE WHEN type_local IN ('Maison', 'Appartement') THEN surface_reelle_bati::DOUBLE END) AS surface,
        max(CASE WHEN type_local IN ('Maison', 'Appartement') THEN nombre_pieces_principales::INT END) AS pieces,
        avg(CASE WHEN type_local IN ('Maison', 'Appartement') THEN longitude::DOUBLE END) AS lon,
        avg(CASE WHEN type_local IN ('Maison', 'Appartement') THEN latitude::DOUBLE END)  AS lat
    FROM r GROUP BY id_mutation
),
-- Terrain : une ligne DVF par parcelle × nature de culture × local ; on dédoublonne avant de sommer
terrain AS (
    SELECT id_mutation, sum(surface) AS terrain
    FROM (SELECT DISTINCT id_mutation, id_parcelle, code_nature_culture, surface_terrain::DOUBLE AS surface
          FROM r WHERE surface_terrain IS NOT NULL)
    GROUP BY id_mutation
)
SELECT m.code_insee, m.lon, m.lat, m.annee, m.neuf, m.dependance,
       m.type_local = 'Appartement' AS appartement,
       least(greatest(m.pieces, 1), 5) AS pieces,
       round(m.surface)::INT AS surface,
       round(m.prix / m.surface)::INT AS prix_m2,
       CASE WHEN m.type_local = 'Appartement' THEN NULL
            WHEN coalesce(t.terrain, 0) < 300 THEN 0
            WHEN t.terrain < 600 THEN 1 ELSE 2 END AS terrain
FROM mut m LEFT JOIN terrain t USING (id_mutation)
WHERE m.n_logements = 1 AND m.n_communes = 1 AND NOT m.local_pro
  AND m.surface BETWEEN 15 AND 400 AND m.pieces >= 1
  AND m.prix / m.surface BETWEEN 500 AND 12000          -- mêmes bornes que l'Observatoire (valeurs aberrantes)
"""


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=_AGENT), timeout=180) as r:
        return r.read()


def telecharger(ile: Ile) -> None:
    ile.brut.mkdir(parents=True, exist_ok=True)
    for a in ANNEES:
        (ile.brut / f"{a}.csv.gz").write_bytes(_get(URL.format(a=a, dep=ile.dep)))


def loyers(codes: list[str], dep: str = "974") -> dict:
    """Pour chaque segment, une ligne par commune (ordre de `codes`) : [loyer, borne basse, borne haute,
    annonces dans la commune, 1 si estimé sur un groupe de communes voisines]."""
    out = {}
    for seg, (fichier, surface) in LOYERS_FICHIERS.items():
        texte = _get(LOYERS + fichier).decode("latin-1")
        par_code = {}
        for r in csv.DictReader(io.StringIO(texte), delimiter=";"):
            if r["DEP"] == dep:
                f = lambda k: round(float(r[k].replace(",", ".")), 2)
                par_code[r["INSEE_C"]] = [f("loypredm2"), f("lwr.IPm2"), f("upr.IPm2"), int(r["nbobs_com"]),
                                          int(r["TYPPRED"] != "commune")]
        out[seg] = {"surface": surface, "communes": [par_code.get(c) for c in codes]}
    return out


def _xy(ile: Ile, lat: float, lon: float) -> tuple[float, float]:
    return (lon - ile.lon0) * ile.kx, (ile.lat0 - lat) * ile.ky


def _hexagone(x: float, y: float, rayon: float) -> tuple[int, int]:
    """Coordonnées axiales (q, r) de l'hexagone « pointe en haut » qui contient le point."""
    q = (math.sqrt(3) / 3 * x - y / 3) / rayon
    r = (2 / 3 * y) / rayon
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = round(cx), round(cy), round(cz)
    dx, dy, dz = abs(rx - cx), abs(ry - cy), abs(rz - cz)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy <= dz:
        rz = -rx - ry
    return rx, rz


def _centre_hex(q: int, r: int, rayon: float) -> tuple[float, float]:
    return rayon * math.sqrt(3) * (q + r / 2), rayon * 1.5 * r


def construire(ile: Ile = ILES["974"]) -> dict:
    lignes = duckdb.sql(VENTES.format(brut=ile.brut.as_posix())).fetchall()
    geo = json.loads(_get(COMMUNES.format(dep=ile.dep)))
    communes = sorted(((f["properties"]["code"], f["properties"]["nom"], f["geometry"]) for f in geo["features"]),
                      key=lambda c: c[1])
    idx_commune = {code: i for i, (code, _, _) in enumerate(communes)}

    def chemin(g) -> str:
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        morceaux = []
        for poly in polys:
            pts, prec = [], None
            for lon, lat in poly[0]:
                p = tuple(round(v) for v in _xy(ile, lat, lon))
                if p != prec:
                    pts.append(f"{p[0]},{p[1]}")
                    prec = p
            morceaux.append("M" + "L".join(pts) + "Z")
        return "".join(morceaux)

    hexagones: dict[tuple[int, int], int] = {}
    col = {k: [] for k in "chtpsmdjna"}
    for code, lon, lat, annee, neuf, dep, appart, pieces, surface, prix_m2, terrain in lignes:
        if code not in idx_commune:
            continue
        h = -1
        if lon is not None and lat is not None:
            h = hexagones.setdefault(_hexagone(*_xy(ile, lat, lon), ile.hex), len(hexagones))
        for k, v in zip("chtpsmdjna", (idx_commune[code], h, int(appart), pieces, surface, prix_m2, int(dep),
                                        -1 if terrain is None else terrain, int(neuf), annee)):
            col[k].append(v)

    return {
        "maj": f"{date.today():%d/%m/%Y}",
        "vue": [W, ile.h],
        "rayon_hex": round(ile.hex, 2),
        "communes": [{"nom": nom, "d": chemin(g)} for _, nom, g in communes],
        "hex": [[round(v, 1) for v in _centre_hex(q, r, ile.hex)] for (q, r) in sorted(hexagones, key=hexagones.get)],
        "ventes": col,
        "loyers": loyers([code for code, _, _ in communes], ile.dep),
    }


def main(dep: str = "974") -> None:
    ile = ILES[dep]
    if not any(ile.brut.glob("*.csv.gz")):
        telecharger(ile)
    data = construire(ile)
    ile.sortie.parent.mkdir(parents=True, exist_ok=True)
    ile.sortie.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{dep} : {len(data['ventes']['m'])} ventes, {len(data['hex'])} hexagones, {ile.sortie.stat().st_size // 1024} Ko")


if __name__ == "__main__":
    main(*sys.argv[1:2])
