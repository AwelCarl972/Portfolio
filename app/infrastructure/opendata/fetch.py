"""Téléchargement des jeux open data : La Réunion, la Martinique (data.gouv.fr) et Statistique Canada.

Filtrage et agrégation faits côté serveur (select / where / group_by) : on ne rapatrie que l'utile.
    python -m app.infrastructure.opendata.fetch
"""
import csv
import gzip
import io
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

BASE = "https://data.regionreunion.com/api/explore/v2.1/catalog/datasets"
RAW = Path("data/raw")

DATASETS: dict[str, tuple[str, dict]] = {
    # Transactions immobilières (DVF) 2014-2025 : maisons et appartements vendus
    "dvf": ("demande-de-valeurs-foncierespublic", {
        "select": "datemut, l_codinsee, valeurfonc, sbati, libtypbien, vefa",
        "where": "libnatmut = 'Vente' AND libtypbien IN ('UNE MAISON', 'UN APPARTEMENT')"}),
    # Revenus, pauvreté, inégalités à l'IRIS (INSEE Filosofi 2014)
    "revenus_iris": ("revenus-declares-pauvrete-et-niveau-de-vie-en-2015-irispublic", {
        "select": "iris, libiris, com, libcom, dec_med14, dec_tp6014, dec_gi14, dec_d114, dec_d914, "
                  "dec_pcho14, dec_ppen14, pop_menages_en_2014_princ",
        "where": "code_dep = '974'"}),
    # Population légale des communes (tous millésimes)
    "population": ("population-francaise-communespublic", {
        "select": "code_insee, nom_de_la_commune, population_municipale, superficie, annee_recensement",
        "where": "code_departement = '974'"}),
    # Demandeurs d'emploi inscrits, par commune et par mois
    "chomage": ("demandeurs-d-emploi-inscrits-a-pole-emploi-par-commune-a-la-reunion", {
        "select": "code_commune_insee, nom_de_la_commune, date, inscrits"}),
    # Permis de construire créant des logements
    "permis": ("liste-des-permis-de-construire-et-autres-autorisations-d-urbanisme-a-la-reunion", {
        "select": "num_dau, comm, type_dau, date_reelle_autorisation, nb_lgt_tot_crees, nb_lgt_ind_crees, "
                  "nb_lgt_col_crees, nb_lgt_pret_loc_social, surf_hab_creee"}),
    # Accidents corporels de la circulation (BAAC) 2016-2019, une ligne par usager
    "accidents": ("bases-de-donnees-annuelles-des-accidents-corporels-de-la-circulation-routiere", {
        "select": "num_acc, datetime, an, mois, hrmn, com, nom_com, lum, atm, agg, catr, surf, grav, "
                  "catu, catv, sexe, an_nais, lat, long"}),
    # Météo SYNOP tri-horaire, station Gillot-Aéroport (seule station 974 du jeu), 2010 -> aujourd'hui
    "meteo_gillot": ("donnees-synop-essentielles-ommpublic", {
        "select": "date, tc, u, rr3, ff, raf10, pmer_hpa",
        "where": "code_dep = '974'"}),
}

# Fichiers téléchargés tels quels (pas d'API de filtrage) : base climatologique Météo-France,
# relevés mensuels de toutes les stations de La Réunion (data.gouv.fr / meteo.data.gouv.fr)
MF = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/MENS"
FILES: dict[str, str] = {
    "meteo_mens_1950_2024": f"{MF}/MENSQ_974_previous-1950-2024.csv.gz",
    "meteo_mens_2025_2026": f"{MF}/MENSQ_974_latest-2025-2026.csv.gz",
}


# Statistique Canada, tableaux historiques des recensements (1951-2021) : archive zip, on n'en garde que le CSV
STATCAN = "https://www150.statcan.gc.ca/n1/tbl/csv/{pid}-eng.zip"
TABLES: dict[str, str] = {
    "statcan_langue_maternelle": "15100031",   # langue maternelle, 1951-2021
    "statcan_plos": "15100032",                # première langue officielle parlée, 1971-2021
    "statcan_connaissance": "15100004",        # connaissance des langues officielles (bilinguisme), 1951-2021
    "statcan_langue_maison": "15100033",       # langue parlée le plus souvent à la maison, 1971-2021
}
# Comparatif des villes : tableaux récents, recompressés en gzip (le revenu seul pèse 45 Mo décompressé)
TABLES_GZ: dict[str, str] = {
    "statcan_mbm": "11100066",          # seuils de la mesure du panier de consommation (MPC), 2002-2025
    "statcan_loyers": "34100133",       # loyers moyens SCHL par ville et taille de logement, 1987-2025
    "statcan_revenus": "11100190",      # revenu médian après impôt par type de famille, 1976-2024
    "statcan_chomage_rmr": "14100385",  # enquête sur la population active, annuel par ville, 2006-2024
    "statcan_criminalite": "35100026",  # indice de gravité de la criminalité, 1998-2025
    "statcan_satisfaction": "13100843", # satisfaction à l'égard de la vie par province, 2021-2025
}
# Immigration, Réfugiés et Citoyenneté Canada : résidents permanents par ville de destination, mensuel depuis 2015
IRCC = "https://www.ircc.canada.ca/opendata-donneesouvertes/data/"
IRCC_FILES: dict[str, str] = {
    "ircc_francophones_rmr": "ODP-French-speaking-PR-CMA.csv",  # résidents permanents d'expression française, hors Québec
    "ircc_rp_rmr": "ODP-PR-PT_CMA.csv",                         # tous les résidents permanents
}
# EDF à La Réunion (opendata-reunion.edf.fr, plateforme data-fair) : pages de 10 000 lignes, lien « next » fourni
EDF = "https://opendata-reunion.edf.fr/data-fair/api/v1/datasets/{id}/lines"
EDF_DATASETS: dict[str, str] = {
    "edf_horaire": "p71tn4v1flbx5345oaj0xmfn",  # production par filière et coût moyen, au pas horaire, 2019-2024
    "edf_annuel": "bgsxf72q0jmza3q4ed6qon2n",   # production annuelle validée par filière et part renouvelable, 2018-2024
    "edf_co2": "zmuebeju721pnwjf7g6m1cdg",      # émissions annuelles de CO2 de la production électrique, 2014-2024
    "edf_conso": "y-lrvrtj10y9rmewc5vigrh-",    # consommation annuelle par commune et secteur
}
# Les mêmes quatre jeux pour la Martinique, mêmes colonnes, sur le portail national d'EDF (même plateforme data-fair)
EDF_972 = "https://opendata.edf.fr/data-fair/api/v1/datasets/{id}/lines"
EDF_DATASETS_972: dict[str, str] = {
    "edf_horaire_972": "j-52hkpz8u5ia4qwfytvnimm",
    "edf_annuel_972": "lip-fvwxnaxjqkgt27eqigxp",
    "edf_co2_972": "ks-qr1k-1gmbsxbkqx-vvhdw",
    "edf_conso_972": "arwnmd1vyjg0asuy4oj7p0o4",
}
_AGENT = {"User-Agent": "opendata-fetch/1.0"}  # les deux serveurs rejettent l'agent par défaut « Python-urllib » (403)

# Commande publique (DECP, data.economie.gouv.fr) : marchés de travaux (CPV 45) exécutés à La Réunion.
# Deux formats réglementaires coexistent : l'arrêté de 2019 (jusqu'en 2023) et celui de 2022 (publié depuis 2024).
DECP = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/{ds}/exports/csv?"
_DECP_COMMUN = ("id, acheteur_id, titulaire_id_1, titulaire_typeidentifiant_1, nature, objet, codecpv, procedure, "
                "dureemois, datenotification, montant, formeprix, lieuexecution_code, lieuexecution_typecode")
DECP_DATASETS: dict[str, tuple[str, str]] = {
    "decp_arrete2019": ("decp-v3-marches-valides", _DECP_COMMUN),
    "decp_arrete2022": ("decp-2022-marches-valides", _DECP_COMMUN + ", offresrecues, typegroupementoperateurs"),
}
_DECP_OU = "startswith(lieuexecution_code, '974') AND startswith(codecpv, '45')"

# Répertoire SIRENE (recherche-entreprises.api.gouv.fr) : nom, taille et implantation des titulaires et des acheteurs.
# Les dirigeants ne sont pas conservés, et un entrepreneur individuel n'est jamais nommé (c'est une personne).
SIRENE = "https://recherche-entreprises.api.gouv.fr/search?per_page=1&q="
SIRENE_CHAMPS = ["siret", "siren", "nom", "categorie", "nature_juridique", "naf", "section", "cp_etablissement", "dep_siege"]


# Martinique (972) : mêmes marchés de travaux, même enrichissement SIRENE, fichiers suffixés « _972 »
DECP_972: dict[str, str] = {"decp_arrete2019_972": "decp_arrete2019", "decp_arrete2022_972": "decp_arrete2022"}

# Ventes immobilières des deux îles (DVF géolocalisé d'Etalab, un fichier par année et par département) : même source
# et mêmes années pour la Martinique et La Réunion, pour que la page comparative compare ce qui est comparable
DVF_GEO = "https://files.data.gouv.fr/geo-dvf/latest/csv/{an}/departements/{dep}.csv.gz"
DVF_ANNEES = range(2021, 2026)
DVF_CHAMPS = ["id_mutation", "date_mutation", "nature_mutation", "valeur_fonciere", "code_commune", "nom_commune",
              "id_parcelle", "lot1_numero", "type_local", "surface_reelle_bati", "nombre_pieces_principales",
              "longitude", "latitude", "nb_communes"]
DVF_NATURES = ("Vente", "Vente en l'état futur d'achèvement")   # ventes classiques et ventes sur plan (neuf)


# Communes des deux îles : population légale la plus récente et superficie (API Découpage administratif)
COMMUNES = "https://geo.api.gouv.fr/communes?codeDepartement={dep}&fields=code,nom,population,surface"
ILES = {"dvf_972": "972", "dvf_974": "974", "communes_972": "972", "communes_974": "974"}


def _communes(dep: str) -> bytes:
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=["code", "nom", "population", "surface"], extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(json.loads(_get(COMMUNES.format(dep=dep))))
    return out.getvalue().encode("utf-8")


def _loyers_iles() -> bytes:
    """Carte des loyers 2025 (ANIL) : loyer d'annonce prédit par commune, pour les quatre biens de référence,
    lignes des deux îles seulement. Mêmes fichiers que la carte des prix de l'observatoire."""
    from .dvf_carte import LOYERS, LOYERS_FICHIERS
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["segment", "surface_ref", "code", "loyer_m2", "bas_m2", "haut_m2", "annonces", "maille"])
    for seg, (fichier, surface) in LOYERS_FICHIERS.items():
        for r in csv.DictReader(io.StringIO(_get(LOYERS + fichier).decode("latin-1")), delimiter=";"):
            if r["DEP"] in ("972", "974"):
                f = lambda k: r[k].replace(",", ".")
                w.writerow([seg, surface, r["INSEE_C"], f("loypredm2"), f("lwr.IPm2"), f("upr.IPm2"), r["nbobs_com"],
                            int(r["TYPPRED"] != "commune")])
    return out.getvalue().encode("utf-8")


def _decp(name: str) -> bytes:
    dep = "972" if name in DECP_972 else "974"
    ds, select = DECP_DATASETS[DECP_972.get(name, name)]
    ou = _DECP_OU.replace("'974'", f"'{dep}'")
    return _get(DECP.format(ds=ds) + urllib.parse.urlencode({"delimiter": ";", "select": select, "where": ou}))


def _dvf(dep: str) -> bytes:
    """Ventes et ventes sur plan, lignes des locaux seulement (une vente de maison avec garage = deux lignes, même
    mutation ; un même local peut aussi revenir sur plusieurs lignes, une par parcelle ou nature de culture)."""
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=DVF_CHAMPS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for an in DVF_ANNEES:
        texte = gzip.decompress(_get(DVF_GEO.format(an=an, dep=dep))).decode("utf-8")
        lignes = [r for r in csv.DictReader(io.StringIO(texte)) if r["nature_mutation"] in DVF_NATURES]
        # Communes de la mutation, lignes de terrain comprises (avant de les écarter) : une vente à cheval sur deux
        # communes est exclue, comme dans la carte des prix
        communes: dict[str, set] = {}
        for r in lignes:
            communes.setdefault(r["id_mutation"], set()).add(r["code_commune"])
        w.writerows({**r, "nb_communes": len(communes[r["id_mutation"]])} for r in lignes if r["type_local"])
    return out.getvalue().encode("utf-8")


def _sirets(fichiers=tuple(DECP_DATASETS)) -> list[str]:
    """Identifiants SIRET (14 chiffres) des titulaires et des acheteurs, lus dans les fichiers DECP."""
    vus: set[str] = set()
    for name in fichiers:
        with open(RAW / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                for col in ("titulaire_id_1", "acheteur_id"):
                    v = (row[col] or "").strip()
                    if v.isdigit() and len(v) in (13, 14):  # un SIRET lu comme nombre perd son zéro de tête
                        vus.add(v.zfill(14))
    return sorted(vus)


def _sirene(out_name: str = "sirene_decp", fichiers=tuple(DECP_DATASETS)) -> bytes:
    """Une requête par SIRET (7 par seconde au plus). Les réponses déjà obtenues sont gardées : relancer ne refait que le reste."""
    import time
    out_path = RAW / f"{out_name}.csv"
    deja: dict[str, dict] = {}
    if out_path.exists():
        with open(out_path, encoding="utf-8", newline="") as f:
            deja = {r["siret"]: r for r in csv.DictReader(f)}
    lignes = []
    for siret in _sirets(fichiers):
        if siret in deja:
            lignes.append(deja[siret])
            continue
        time.sleep(0.16)
        try:
            res = json.loads(_get(SIRENE + siret)).get("results") or []
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(5)
            res = json.loads(_get(SIRENE + siret)).get("results") or []
        r = res[0] if res else {}
        if r.get("siren") != siret[:9]:  # recherche plein texte : une autre entreprise peut répondre
            lignes.append({"siret": siret})
            continue
        etab = next((e for e in r.get("matching_etablissements") or [] if e.get("siret") == siret), {})
        individuel = (r.get("nature_juridique") or "").startswith("1")
        lignes.append({"siret": siret, "siren": r.get("siren"),
                       "nom": "(entrepreneur individuel)" if individuel else r.get("nom_raison_sociale") or r.get("nom_complet"),
                       "categorie": r.get("categorie_entreprise"), "nature_juridique": r.get("nature_juridique"),
                       "naf": r.get("activite_principale"), "section": r.get("section_activite_principale"),
                       "cp_etablissement": etab.get("code_postal"), "dep_siege": (r.get("siege") or {}).get("departement")})
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=SIRENE_CHAMPS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(lignes)
    return out.getvalue().encode("utf-8")

# Recensement 2021 par ville (tableau 98-10-0192-01, 29 Mo zippé) : l'API web de Statistique Canada ne renvoie que les
# cellules demandées. Coordonnée = géographie.genre.âge.langue_maison.première_langue_officielle (+ 5 zéros)
WDS = "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromCubePidCoordAndLatestNPeriods"
RECENSEMENT_PID = 98100192
RECENSEMENT_GEOS = {24: "Moncton (CMA), N.B.", 12: "Halifax (CMA), N.S.", 86: "Ottawa - Gatineau (Ontario part) (CMA), Ont.",
                    68: "Greater Sudbury (CMA), Ont.", 100: "Toronto (CMA), Ont.", 110: "Winnipeg (CMA), Man.",
                    126: "Edmonton (CMA), Alta.", 123: "Calgary (CMA), Alta.", 166: "Vancouver (CMA), B.C."}
RECENSEMENT_CELLULES = {  # (âge, langue de la maison, première langue officielle) : 1 = total ; âge 2 = 0-14 ans ; maison 5 = français ; PLOP 3 = français
    "population": (1, 1, 1), "plop_fr": (1, 1, 3), "plop_fr_maison_fr": (1, 5, 3),
    "enfants": (2, 1, 1), "enfants_plop_fr": (2, 1, 3),
}


def _recensement_villes() -> bytes:
    demandes = [{"productId": RECENSEMENT_PID, "coordinate": f"{g}.1.{a}.{m}.{p}.0.0.0.0.0", "latestN": 1}
                for g in RECENSEMENT_GEOS for a, m, p in RECENSEMENT_CELLULES.values()]
    req = urllib.request.Request(WDS, data=json.dumps(demandes).encode(), headers={**_AGENT, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        reponses = json.loads(r.read())
    cle = {coord: (RECENSEMENT_GEOS[g], nom) for g in RECENSEMENT_GEOS for nom, (a, m, p) in RECENSEMENT_CELLULES.items()
           for coord in [f"{g}.1.{a}.{m}.{p}.0.0.0.0.0"]}
    lignes = ["geo,mesure,valeur"]
    for rep in reponses:
        o = rep["object"]
        geo, mesure = cle[o["coordinate"]]
        lignes.append(f'"{geo}",{mesure},{o["vectorDataPoint"][0]["value"]}')
    return ("\n".join(lignes) + "\n").encode()


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=_AGENT), timeout=300) as r:
        return r.read()


def _edf(dataset: str, base: str = EDF) -> bytes:
    url = base.format(id=dataset) + "?size=10000"
    lignes: list[dict] = []
    while url:
        page = json.loads(_get(url))
        lignes += page["results"]
        url = page.get("next") if page["results"] else None
    champs = list(dict.fromkeys(k for l in lignes for k in l if not k.startswith("_")))  # une valeur vide est omise du JSON
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=champs, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(lignes)
    return out.getvalue().encode("utf-8")


def fetch(name: str) -> Path:
    if name == "loyers_iles":
        out = RAW / f"{name}.csv"
        out.write_bytes(_loyers_iles())
        return out
    if name in DECP_972 or name in ILES or name == "sirene_decp_972":
        out = RAW / f"{name}.csv"
        out.write_bytes(_decp(name) if name in DECP_972 else _dvf(ILES[name]) if name.startswith("dvf_")
                        else _communes(ILES[name]) if name in ILES else _sirene("sirene_decp_972", tuple(DECP_972)))
        return out
    if name in DECP_DATASETS or name == "sirene_decp":
        out = RAW / f"{name}.csv"
        out.write_bytes(_decp(name) if name in DECP_DATASETS else _sirene())
        return out
    if name in EDF_DATASETS or name in EDF_DATASETS_972:
        out = RAW / f"{name}.csv"
        out.write_bytes(_edf(EDF_DATASETS[name]) if name in EDF_DATASETS else _edf(EDF_DATASETS_972[name], EDF_972))
        return out
    if name in TABLES or name in TABLES_GZ:
        pid = TABLES.get(name) or TABLES_GZ[name]
        with zipfile.ZipFile(io.BytesIO(_get(STATCAN.format(pid=pid)))) as z:
            csv = z.read(f"{pid}.csv")  # le fichier _MetaData n'est pas chargé
        out = RAW / f"{name}.csv" if name in TABLES else RAW / f"{name}.csv.gz"
        out.write_bytes(csv if name in TABLES else gzip.compress(csv))
        return out
    if name in IRCC_FILES:
        out = RAW / f"{name}.csv"
        out.write_bytes(_get(IRCC + IRCC_FILES[name]))
        return out
    if name == "statcan_recensement_villes":
        out = RAW / f"{name}.csv"
        out.write_bytes(_recensement_villes())
        return out
    if name in FILES:
        url, out = FILES[name], RAW / f"{name}.csv.gz"
    else:
        dataset, params = DATASETS[name]
        url = f"{BASE}/{dataset}/exports/csv?" + urllib.parse.urlencode({"delimiter": ";", **params})
        out = RAW / f"{name}.csv"
    with urllib.request.urlopen(url, timeout=300) as r:
        out.write_bytes(r.read())
    return out


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    for n in sys.argv[1:] or [*DATASETS, *FILES, *TABLES, *TABLES_GZ, *IRCC_FILES, "statcan_recensement_villes", *EDF_DATASETS, *EDF_DATASETS_972,
                                *DECP_DATASETS, "sirene_decp",  # SIRENE après les DECP : il les lit
                                *ILES, "loyers_iles", *DECP_972, "sirene_decp_972"]:
        p = fetch(n)
        print(f"{n:22} {p.stat().st_size / 1024:9.0f} Ko")
