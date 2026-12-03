"""Télécharge les copropriétés d'un département et les écrit en points GeoJSON.

Source : registre national d'immatriculation des copropriétés (data.gouv.fr), lu par l'API tabulaire de
data.gouv pour éviter de télécharger le fichier national de 450 Mo. Les noms de communes saisis par les syndics
(« ST PAUL », « Saint-Paul »...) sont remplacés par les noms officiels, retrouvés par le code commune.

    python preparer_coproprietes.py 974 donnees/reunion
    python preparer_coproprietes.py 972 donnees/martinique
"""
import json
import os
import sys
import time
import urllib.request

RESSOURCE = "cc062fa7-4a80-449c-ab73-d2856b455ec9"  # fichier du 3e trimestre 2025
COLONNES = ("numero_d_immatriculation,code_officiel_commune,numero_et_voie_adresse_de_reference,"
            "nombre_total_de_lots,nombre_de_lots_a_usage_d_habitation,type_de_syndic_benevole_professionnel_non_connu,"
            "raison_sociale_du_representant_legal,periode_de_construction,lat,long")
PERIODES = {"AVANT_1949": "avant 1949", "DE_1949_A_1960": "1949-1960", "DE_1961_A_1974": "1961-1974",
            "DE_1975_A_1993": "1975-1993", "DE_1994_A_2000": "1994-2000", "DE_2001_A_2010": "2001-2010",
            "A_COMPTER_DE_2011": "depuis 2011"}
SYNDICS = {"professionnel": "professionnel", "bénévole": "bénévole"}


def lire_json(url):
    with urllib.request.urlopen(url, timeout=120) as rep:
        return json.load(rep)


def main(departement, dossier):
    os.makedirs(dossier, exist_ok=True)
    communes = lire_json(f"https://geo.api.gouv.fr/communes?codeDepartement={departement}&format=geojson"
                         "&geometry=contour&fields=nom,code,population")
    with open(os.path.join(dossier, "communes.geojson"), "w", encoding="utf-8") as fh:
        json.dump(communes, fh, ensure_ascii=False)
    noms = {f["properties"]["code"]: f["properties"]["nom"] for f in communes["features"]}

    url = (f"https://tabular-api.data.gouv.fr/api/resources/{RESSOURCE}/data/"
           f"?code_officiel_departement__exact={departement}&page_size=50&columns={COLONNES}")
    lignes = []
    while url:
        page = lire_json(url)
        lignes += page["data"]
        url = page["links"].get("next")
        time.sleep(0.15)

    points, sans_coord = [], 0
    for r in lignes:
        if r["lat"] is None or r["long"] is None:
            sans_coord += 1
            continue
        points.append({"type": "Feature",
                       "geometry": {"type": "Point", "coordinates": [r["long"], r["lat"]]},
                       "properties": {
                           "immatriculation": r["numero_d_immatriculation"],
                           "commune": noms.get(r["code_officiel_commune"], "non renseignée"),
                           "adresse": r["numero_et_voie_adresse_de_reference"],
                           "lots": r["nombre_total_de_lots"],
                           "lots_habitation": r["nombre_de_lots_a_usage_d_habitation"],
                           "syndic_type": SYNDICS.get(r["type_de_syndic_benevole_professionnel_non_connu"],
                                                      "aucun connu"),
                           "syndic": r["raison_sociale_du_representant_legal"],
                           "construction": PERIODES.get(r["periode_de_construction"], "non renseignée")}})
    with open(os.path.join(dossier, "coproprietes.geojson"), "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": points}, fh, ensure_ascii=False)
    print(f"{departement} : {len(lignes)} copropriétés, {len(points)} géolocalisées, {sans_coord} sans coordonnées")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
