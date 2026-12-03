"""Prépare les couches des cartes « pluie » et « électricité » d'une île, en GeoJSON (WGS84).

Pluie : fichiers mensuels de Météo-France (MENSQ_974 / MENSQ_972, data.gouv). Pour chaque station, on calcule la
pluie annuelle moyenne sur la normale climatique 1991-2020, en ne gardant que les années complètes (12 mois
renseignés), et les stations qui ont au moins 10 années complètes.

Électricité : OpenStreetMap, extrait par l'API Overpass (fichier osm_electricite.json) : lignes et câbles 63 kV,
postes sources, centrales avec leur filière et leur puissance.

    python preparer_climat_energie.py reunion
    python preparer_climat_energie.py martinique
"""
import csv
import gzip
import io
import json
import os
import re
import sys
from collections import defaultdict

ICI = os.path.dirname(os.path.abspath(__file__))
ANNEES = range(1991, 2021)
MIN_ANNEES = 10


def ecrire(chemin, features):
    with open(chemin, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": features}, fh, ensure_ascii=False)


def pluie(dossier):
    mois = defaultdict(dict)  # (poste) -> {(année, mois): mm}
    infos = {}
    with gzip.open(os.path.join(dossier, "meteo_mens_1950_2024.csv.gz"), "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            an, m = int(r["AAAAMM"][:4]), int(r["AAAAMM"][4:])
            if an not in ANNEES or r["RR"] == "":
                continue
            mois[r["NUM_POSTE"]][(an, m)] = float(r["RR"])
            infos[r["NUM_POSTE"]] = (r["NOM_USUEL"], float(r["LAT"]), float(r["LON"]), int(r["ALTI"] or 0))
    points = []
    for poste, valeurs in mois.items():
        totaux = [sum(valeurs[(an, m)] for m in range(1, 13)) for an in ANNEES
                  if all((an, m) in valeurs for m in range(1, 13))]
        if len(totaux) < MIN_ANNEES:
            continue
        nom, lat, lon, alti = infos[poste]
        nom = nom.split("_")[0].title().replace(" De ", " de ").replace(" Du ", " du ").replace(" La ", " la ")
        points.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                       "properties": {"poste": poste, "nom": nom, "altitude": alti,
                                      "pluie_mm": round(sum(totaux) / len(totaux)), "annees": len(totaux)}})
    ecrire(os.path.join(dossier, "pluie_stations.geojson"), points)
    return len(points), min(p["properties"]["pluie_mm"] for p in points), max(p["properties"]["pluie_mm"] for p in points)


def _mw(v):
    m = re.match(r"([\d.]+)\s*MW", v or "")
    return float(m.group(1)) if m else None


def _filiere(ile, t):
    src, nom = t.get("plant:source") or "", t.get("name") or ""
    if src in ("solar", "wind", "hydro", "waste"):
        return {"solar": "solaire", "wind": "eolien", "hydro": "hydraulique", "waste": "dechets"}[src]
    if ile == "reunion":
        # OSM dit encore « biomasse » pour Port-Est et « charbon » pour le Gol et Bois-Rouge : depuis 2023-2024, le Gol et
        # Bois-Rouge brûlent bagasse et bois, Port-Est et les turbines tournent au bioliquide.
        return "biomasse" if ("Gol" in nom or "Bois-Rouge" in nom) else "thermique"
    return "biomasse" if "biomass" in src else "thermique"


def _centre(e):
    if e["type"] == "node":
        return e["lon"], e["lat"]
    if "bounds" in e:
        b = e["bounds"]
        return (b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2
    g = e["geometry"]
    return sum(p["lon"] for p in g) / len(g), sum(p["lat"] for p in g) / len(g)


def _isole(e):
    """Segments récents de la Plaine des Cafres, étiquetés 63 kV dans OSM mais reliés à aucun poste ni à aucune ligne
    63 kV : vraisemblablement du réseau de distribution mal étiqueté (vérifié le 03/12/2026). Écartés de la carte."""
    g = e["geometry"]
    lat, lon = sum(p["lat"] for p in g) / len(g), sum(p["lon"] for p in g) / len(g)
    return e["id"] > 1_000_000_000 and -21.25 < lat < -21.15 and 55.50 < lon < 55.60


def electricite(ile, dossier):
    with open(os.path.join(dossier, "osm_electricite.json"), encoding="utf-8") as fh:
        elements = json.load(fh)["elements"]
    lignes, postes, centrales = [], [], []
    for e in elements:
        t = e["tags"]
        p, tension = t.get("power"), t.get("voltage") or ""
        if p in ("line", "cable") and "63000" in tension and not (ile == "reunion" and _isole(e)):
            lignes.append({"type": "Feature", "properties": {"type": "souterraine" if p == "cable" else "aérienne"},
                           "geometry": {"type": "LineString", "coordinates": [[q["lon"], q["lat"]] for q in e["geometry"]]}})
        elif p == "substation" and "63000" in tension:
            postes.append({"type": "Feature", "properties": {"nom": t.get("name") or "Poste 63 kV"},
                           "geometry": {"type": "Point", "coordinates": list(_centre(e))}})
        elif p == "plant":
            centrales.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": list(_centre(e))},
                              "properties": {"nom": t.get("name") or "", "filiere": _filiere(ile, t),
                                             "mw": _mw(t.get("plant:output:electricity")),
                                             "exploitant": t.get("operator") or ""}})
    ecrire(os.path.join(dossier, "electricite_lignes.geojson"), lignes)
    ecrire(os.path.join(dossier, "electricite_postes.geojson"), postes)
    ecrire(os.path.join(dossier, "electricite_centrales.geojson"), centrales)
    mw = defaultdict(float)
    for c in centrales:
        mw[c["properties"]["filiere"]] += c["properties"]["mw"] or 0
    return len(lignes), len(postes), len(centrales), {k: round(v) for k, v in mw.items()}


if __name__ == "__main__":
    ile = sys.argv[1]
    dossier = os.path.join(ICI, "donnees", ile)
    print(ile, "pluie : stations, min, max =", pluie(dossier))
    print(ile, "électricité : lignes, postes, centrales, MW par filière =", electricite(ile, dossier))
