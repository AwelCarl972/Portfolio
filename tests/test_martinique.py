"""Pages Martinique et La Réunion – Martinique : les deux îles chargées dans les mêmes tables, avec les mêmes règles."""
from pathlib import Path

import pytest

from app.application.use_cases.comparatif import ComparatifShowcase
from app.application.use_cases.martinique import MartiniqueShowcase
from app.domain.iles import ILES, INTERCOS, LOYER_SEGMENTS, ZONES, implantation, interco, pieces, vente_retenue, zone
from app.infrastructure.sql.iles_repository import FICHIERS, DuckIlesRepository
from app.infrastructure.sql.repository import Database

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def test_domain():
    codes = [c for _, _, cs in INTERCOS for c in cs]
    assert len(codes) == len(set(codes)) == 34  # les 34 communes de Martinique, chacune dans une seule agglomération
    assert sum(len(cs) for _, cs in ZONES["La Réunion"]) == 24
    assert interco("97209") == "Centre (CACEM)" and interco("97231") == "Sud (Espace Sud)" and interco("97203") == "Nord (Cap Nord)"
    assert zone("97415") == "Ouest" and zone("97209") == "Centre (CACEM)"
    assert vente_retenue(1, 0, 60, 150_000) and not vente_retenue(2, 0, 60, 150_000) and not vente_retenue(1, 1, 60, 150_000)
    assert not vente_retenue(1, 0, 10, 50_000) and not vente_retenue(1, 0, 60, 1_000_000)
    assert not vente_retenue(1, 0, 60, 150_000, pieces=0) and not vente_retenue(1, 0, 60, 150_000, nb_communes=2)
    assert pieces(1) == "T1" and pieces(7) == "T5 et plus" and pieces(0) is None
    assert implantation("97232") == "Sur l'île" and implantation("97400", "La Réunion") == "Sur l'île"
    assert implantation("97400") == "Hors de l'île" and implantation(None) == "Inconnue"


@pytest.fixture(scope="module")
def repo():
    if not all((RAW / f"{f}.csv").exists() for f in FICHIERS):
        pytest.skip("données absentes : python -m app.infrastructure.opendata.fetch " + " ".join(FICHIERS))
    r = DuckIlesRepository(Database(":memory:"), RAW)
    assert r.load()
    return r


def test_sql_rules_match_domain(repo):
    # Le SQL applique les règles du domaine : chaque vente retenue l'est aussi par la fonction Python, et réciproquement
    rows = repo.db.rows("""SELECT nb_logements, nb_locaux, surface, prix, pieces, nb_communes,
                                  id_mutation IN (SELECT id_mutation FROM il_vente) AS retenue
                           FROM il_mutation""")
    assert all(vente_retenue(r["nb_logements"], r["nb_locaux"], r["surface"], r["prix"], r["pieces"], r["nb_communes"]) == r["retenue"]
               for r in rows)
    rows = repo.db.rows("SELECT DISTINCT pieces, taille FROM il_vente")
    assert all(pieces(r["pieces"]) == r["taille"] for r in rows)
    rows = repo.db.rows("SELECT ile, code_insee, zone FROM il_commune")
    assert len(rows) == 58 and all(zone(r["code_insee"]) == r["zone"] for r in rows)
    assert {r["ile"] for r in rows} == {n for n, _ in ILES}


def test_each_sale_and_contract_belongs_to_its_island(repo):
    deps = dict(ILES)
    for r in repo.db.rows("SELECT ile, count(*) FILTER (WHERE NOT starts_with(code_insee, d.dep)) AS n FROM il_vente JOIN il_ile d USING (ile) GROUP BY 1"):
        assert r["n"] == 0, r
    assert repo.db.rows("SELECT count(*) - count(DISTINCT id_mutation) AS n FROM il_vente")[0]["n"] == 0
    assert set(deps) == {r["ile"] for r in repo.db.rows("SELECT DISTINCT ile FROM il_marche")}


def test_repeated_ceilings_are_counted_once(repo):
    assert repo.db.rows("""SELECT count(*) AS n FROM (SELECT ile, acheteur_siret, objet, titulaire_siret, montant FROM il_attribution
                           WHERE nature = 'Marché subséquent' GROUP BY ALL HAVING count(*) > 1)""")[0]["n"] == 0
    for r in repo.db.rows("SELECT ile, sum(montant) FILTER (WHERE compte_au_total) AS total, sum(montant_part) AS parts FROM il_marche GROUP BY 1"):
        assert r["parts"] == pytest.approx(r["total"], rel=1e-9)


def test_one_buyer_and_one_contractor_line_per_island(repo):
    assert repo.db.rows("SELECT count(*) - count(DISTINCT (ile, acheteur_siret)) AS n FROM il_acheteur")[0]["n"] == 0
    assert repo.db.rows("SELECT count(*) - count(DISTINCT (ile, titulaire_siret)) AS n FROM il_titulaire")[0]["n"] == 0
    assert repo.db.rows("SELECT count(*) - count(DISTINCT siret) AS n FROM il_sirene")[0]["n"] == 0


def test_individual_entrepreneurs_are_never_named(repo):
    noms = {r["nom"] for r in repo.db.rows("SELECT nom FROM il_sirene WHERE starts_with(nature_juridique, '1')")}
    assert noms <= {"(entrepreneur individuel)"}


def test_every_commune_has_a_rent_for_each_reference_home(repo):
    rows = repo.db.rows("SELECT segment, count(*) AS n, count(*) FILTER (WHERE loyer_m2 BETWEEN bas_m2 AND haut_m2) AS ok FROM il_loyer GROUP BY 1")
    assert {r["segment"] for r in rows} == {c for c, _, _ in LOYER_SEGMENTS}
    assert all(r["n"] == 58 and r["ok"] == 58 for r in rows), rows


def test_tables_keep_the_same_sales_as_the_price_map(repo):
    # La carte (static/immo/*.json, construite par dvf_carte.py) et les tableaux appliquent la même règle
    import json
    statique = Path(__file__).resolve().parents[1] / "app" / "presentation" / "web" / "static" / "immo"
    for ile, fichier in [("Martinique", "ventes-972.json"), ("La Réunion", "ventes.json")]:
        carte = len(json.loads((statique / fichier).read_text(encoding="utf-8"))["ventes"]["m"])
        n = repo.db.rows(f"SELECT count(*) AS n FROM il_vente WHERE ile = '{ile}'")[0]["n"]
        assert n == carte, (ile, n, carte)


def test_martinique_page(repo):
    page = MartiniqueShowcase(repo).page()
    i, k = page["immo"], page["kpis"]
    assert i["an_min"] == 2021 and i["ventes"] > 5000 and 1000 < i["m2_appart"] < 6000
    assert [r["interco"] for r in page["mq_immo_interco"]] == page["intercos"]
    prix = [r["prix_m2"] for r in page["mq_immo_communes"]]
    assert prix == sorted(prix, reverse=True) and len(prix) <= 34
    assert k["ile"] == "Martinique" and k["marches"] > 1000 and 0 < k["part_locale_pct"] <= 100
    assert page["reunion"]["ile"] == "La Réunion" and page["reunion"]["marches"] > k["marches"]
    assert "Collectivité territoriale (CTM)" in {r["type_acheteur"] for r in page["mq_acheteurs_type"]}
    assert sum(r["part_montant_pct"] for r in page["mq_acheteurs_type"]) == pytest.approx(100, abs=0.5)
    assert all("972" in s["fichier"] for s in page["sources"])
    assert all(q in page["sql"] for q in ["il_vente", "il_marche", "mq_immo_communes", "mq_qualite"])


def test_comparison_page(repo):
    page = ComparatifShowcase(repo).page()
    iles = [n for n, _ in ILES]
    for bloc in ("portrait", "immo", "commande"):
        assert set(page[bloc]) == set(iles), bloc
    assert page["portrait"]["La Réunion"]["pop"] > 2 * page["portrait"]["Martinique"]["pop"]
    assert page["immo"]["Martinique"]["an_min"] == page["immo"]["La Réunion"]["an_min"]  # mêmes années des deux côtés
    for ile in iles:
        parts = [r["part_montant_pct"] for r in page["cp_acheteurs"] if r["ile"] == ile]
        assert sum(parts) == pytest.approx(100, abs=0.5)
        assert {r["tranche"] for r in page["cp_concurrence"] if r["ile"] == ile} == set(page["tranches"])
    assert "Région, Département ou CTM" in {r["type_acheteur"] for r in page["cp_acheteurs"]}
    rangs = [r["rang"] for r in page["cp_communes"]]
    assert rangs == sorted(rangs) and {r["ile"] for r in page["cp_communes"][:20]} == set(iles)
    for ile in iles:
        lo = page["loyers"][ile]
        assert set(lo) == {s["code"] for s in page["segments"]}
        assert all(lo[c]["min_m2"] <= lo[c]["loyer_m2"] <= lo[c]["max_m2"] for c in lo)
        assert lo["app12"]["loyer_m2"] > lo["app3"]["loyer_m2"]  # le petit logement se loue plus cher au m²
        r = page["rendement"][ile]
        assert r["rendement_pct"] == pytest.approx(1200 * r["loyer_m2"] / r["prix_m2"], abs=0.1)
    assert {r["ile"] for r in page["cp_loyers_zones"]} == set(iles)
    taux = [r["rendement_pct"] for r in page["cp_loyers_communes"]]
    assert taux == sorted(taux, reverse=True)
    assert all(q in page["sql"] for q in ["il_vente", "il_loyer", "cp_immo", "cp_commande", "cp_rendement"])


def test_comparison_page_shows_electricity_when_loaded(repo):
    from app.infrastructure.sql.energie_repository import FICHIERS as EDF, DuckEnergieRepository
    assert ComparatifShowcase(repo).page()["electricite"] is None  # sans les données d'EDF, l'onglet disparaît
    if not all((RAW / f"{f}.csv").exists() for f in EDF):
        pytest.skip("données EDF absentes")
    energie = DuckEnergieRepository(repo.db, RAW)
    assert energie.load()
    page = ComparatifShowcase(repo, energie).page()
    assert set(page["electricite"]) == {n for n, _ in ILES} and "en_iles_part" in page["sql"]
