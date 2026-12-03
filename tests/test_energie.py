from pathlib import Path

import pytest

from app.application.use_cases.energie import EnergieShowcase
from app.domain.energie import COMMUNES, FILIERES, HAUTS, renouvelable
from app.domain.territory import MICRO_REGIONS
from app.infrastructure.sql.energie_repository import FICHIERS, DuckEnergieRepository
from app.infrastructure.sql.repository import Database

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def test_domain():
    assert set(COMMUNES) == set(MICRO_REGIONS) and HAUTS <= set(COMMUNES)
    assert renouvelable("hydraulique") and not renouvelable("charbon")
    assert [c for c, _, r in FILIERES if not r] == ["charbon", "moteurs_diesel", "turbines_a_combustion_fioul"]


@pytest.fixture(scope="module")
def repo():
    if not all((RAW / f"{f}.csv").exists() for f in FICHIERS):
        pytest.skip("données EDF absentes : python -m app.infrastructure.opendata.fetch edf_horaire edf_annuel edf_co2 edf_conso")
    r = DuckEnergieRepository(Database(":memory:"), RAW)
    assert r.load()
    return r


@pytest.fixture(scope="module")
def page(repo):
    return EnergieShowcase(repo).page()


@pytest.fixture(scope="module")
def page_mq(repo):
    return EnergieShowcase(repo, "Martinique").page()


def test_solar_peaks_at_the_same_local_hour_every_year(repo):
    # Sans correction du fuseau, le pic réunionnais de 2024 tomberait à 12 h ou 13 h (heure de Paris) au lieu de 11 h
    pics = repo.db.rows("""SELECT ile, year(heure) AS an, arg_max(h, pv) AS h FROM (
        SELECT ile, heure, hour(heure) AS h, avg(photovoltaique_mw) OVER (PARTITION BY ile, year(heure), hour(heure)) AS pv
        FROM en_horaire) GROUP BY 1, 2""")
    assert {p["h"] for p in pics if p["ile"] == "La Réunion"} == {11}
    assert {p["h"] for p in pics if p["ile"] == "Martinique"} <= {11, 12}  # midi solaire plus tardif, à 61° ouest


def test_one_row_per_hour(repo):
    n = repo.db.rows("SELECT count(*) AS n, count(DISTINCT (ile, heure)) AS d FROM en_horaire")[0]
    assert n["n"] == n["d"]
    for r in repo.db.rows("""SELECT ile, count(*) FILTER (WHERE g > 1) AS n FROM (
                                 SELECT ile, date_diff('hour', heure, lead(heure) OVER (PARTITION BY ile ORDER BY heure)) AS g
                                 FROM en_horaire) GROUP BY 1"""):
        assert r["n"] <= 1, r  # une heure manque dans chaque fichier : on ne l'invente pas


def test_recomputed_renewable_share_matches_edf(page, page_mq):
    for r in page["en_part_q"]:
        assert abs(r["part_enr"] - r["part_enr_publiee"]) < 0.1, r["annee"]
    # En Martinique, la part recalculée dépasse celle d'EDF de moins d'un point, chaque année (écart signalé sur la page)
    for r in page_mq["en_part_q"]:
        assert 0 < r["part_enr"] - r["part_enr_publiee"] < 1, r["annee"]


def test_the_switch(page):
    k = page["kpis"]
    assert k["part_enr_2021"] < 30 and k["part_enr"] > 90
    assert k["co2_kt"] < k["co2_kt_2021"] / 5


def test_every_commune_is_known(page, page_mq):
    assert len(page_mq["en_communes"]) == 34
    assert len(page["en_communes"]) == len(COMMUNES)
    cilaos = next(c for c in page["en_communes"] if c["code_insee"] == "97424")
    assert cilaos["rang"] == len(COMMUNES)  # bourg à 1 200 m : pas de climatisation


def test_martinique_still_runs_on_fuel_oil(page_mq, page):
    k = page_mq["kpis"]
    assert page_mq["ile"] == "Martinique" and k["fioul_pct"] > 60 and k["part_enr"] < 35
    assert all("_972" in s["fichier"] for s in page_mq["sources"]) and not any("_972" in s["fichier"] for s in page["sources"])
    assert page_mq["saisons"][0].startswith("Hivernage") and page["saisons"][0].startswith("Été austral")
    assert page["ecart_saisons_mw"] > 2 * page_mq["ecart_saisons_mw"]  # un climat plus égal en Martinique


def test_both_islands_side_by_side(repo):
    iles = {r["ile"]: r for r in repo.query("en_iles")}
    assert set(iles) == {"La Réunion", "Martinique"} and iles["La Réunion"]["annee"] == iles["Martinique"]["annee"]
    assert iles["La Réunion"]["part_enr"] > 2 * iles["Martinique"]["part_enr"]
    for r in iles.values():
        assert r["part_enr"] + r["fossile_pct"] == pytest.approx(100, abs=0.2)
