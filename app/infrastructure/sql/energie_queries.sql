-- name: en_kpis
-- Chiffres clés de l'île : la dernière année publiée, comparée à 2021 (dernière année « d'avant » à La Réunion) et à 2018
WITH d AS (SELECT max(annee) AS an FROM en_part WHERE ile = $ile),
fioul AS (SELECT annee, sum(mwh) FILTER (WHERE filiere IN ('moteurs_diesel', 'turbines_a_combustion_fioul')) / sum(mwh) AS part
          FROM en_annuel WHERE ile = $ile GROUP BY annee)
SELECT (SELECT an FROM d) AS an,
       (SELECT part_enr FROM en_part WHERE ile = $ile AND annee = (SELECT an FROM d)) AS part_enr,
       (SELECT part_enr FROM en_part WHERE ile = $ile AND annee = 2021) AS part_enr_2021,
       (SELECT part_enr FROM en_part WHERE ile = $ile AND annee = 2018) AS part_enr_2018,
       (SELECT kt FROM en_co2 WHERE ile = $ile AND annee = (SELECT an FROM d)) AS co2_kt,
       (SELECT kt FROM en_co2 WHERE ile = $ile AND annee = 2021) AS co2_kt_2021,
       (SELECT kt FROM en_co2 WHERE ile = $ile AND annee = 2014) AS co2_kt_2014,
       (SELECT sum(mwh) / 1000 FROM en_annuel WHERE ile = $ile AND annee = (SELECT an FROM d) AND filiere = 'charbon') AS charbon_gwh,
       (SELECT sum(mwh) / 1000 FROM en_annuel WHERE ile = $ile AND annee = 2020 AND filiere = 'charbon') AS charbon_gwh_2020,
       (SELECT 100 * part FROM fioul WHERE annee = (SELECT an FROM d)) AS fioul_pct,
       (SELECT total_mwh / 1e6 FROM en_part WHERE ile = $ile AND annee = (SELECT an FROM d)) AS total_twh,
       -- EDF ne publie le coût moyen de production que pour 2019 : on prend la dernière année renseignée et on la nomme
       (SELECT max(year(heure)) FROM en_horaire WHERE ile = $ile AND cout_eur_mwh IS NOT NULL) AS cout_annee,
       (SELECT avg(cout_eur_mwh) FROM en_horaire WHERE ile = $ile AND year(heure) =
           (SELECT max(year(heure)) FROM en_horaire WHERE ile = $ile AND cout_eur_mwh IS NOT NULL)) AS cout_eur_mwh;

-- name: en_mix
-- Production annuelle par filière, en GWh (bilan validé d'EDF)
SELECT annee, filiere, libelle, renouvelable, round(mwh / 1000, 1) AS gwh,
       round(100 * mwh / sum(mwh) OVER (PARTITION BY annee), 1) AS part_pct
FROM en_annuel
WHERE ile = $ile
ORDER BY annee, ordre;

-- name: en_part_q
-- Part renouvelable par année : recalculée et publiée par EDF
SELECT annee, round(total_mwh / 1000) AS total_gwh, round(part_enr, 1) AS part_enr,
       round(part_enr_publiee, 1) AS part_enr_publiee
FROM en_part WHERE ile = $ile ORDER BY annee;

-- name: en_co2_q
-- Émissions directes de CO2 de la production d'électricité, et variation sur un an
SELECT annee, kt, round(100 * (kt / LAG(kt) OVER (ORDER BY annee) - 1), 1) AS variation_pct
FROM en_co2 WHERE ile = $ile ORDER BY annee;

-- name: en_journee
-- Une journée moyenne en 2023, heure par heure (heure locale) : qui produit quand
SELECT hour(heure) AS h, f.libelle, f.ordre,
       round(avg(greatest(CASE f.colonne
           WHEN 'thermique_mw' THEN thermique_mw WHEN 'bagasse_charbon_mw' THEN bagasse_charbon_mw
           WHEN 'hydraulique_mw' THEN hydraulique_mw WHEN 'photovoltaique_mw' THEN photovoltaique_mw
           WHEN 'eolien_mw' THEN eolien_mw ELSE bioenergies_mw END, 0)), 1) AS mw
FROM en_horaire JOIN en_filiere_h f USING (ile)
WHERE ile = $ile AND year(heure) = 2023
GROUP BY ALL
ORDER BY h, f.ordre;

-- name: en_saisons
-- Appel de puissance moyen par heure, saison chaude contre saison fraîche de l'île (2019-2024)
SELECT hour(heure) AS h,
       round(avg(total_mw) FILTER (WHERE s.saison = 'chaude'), 1) AS chaude_mw,
       round(avg(total_mw) FILTER (WHERE s.saison = 'fraiche'), 1) AS fraiche_mw
FROM en_horaire h JOIN en_saison s ON s.ile = h.ile AND s.mois = month(h.heure)
WHERE h.ile = $ile
GROUP BY 1 ORDER BY 1;

-- name: en_pointe
-- L'heure la plus chargée de chaque année, et à quel moment de la journée elle tombe
SELECT year(heure) AS annee, arg_max(heure, total_mw) AS heure_pointe, round(max(total_mw)) AS pointe_mw,
       round(avg(total_mw)) AS moyenne_mw
FROM en_horaire WHERE ile = $ile GROUP BY 1 ORDER BY 1;

-- name: en_communes
-- Consommation résidentielle moyenne par compteur, par commune (dernière année publiée)
WITH d AS (SELECT max(annee) AS an FROM en_conso WHERE ile = $ile)
SELECT annee, nom, code_insee, hauts, region, round(mwh) AS mwh, compteurs,
       round(1000 * mwh / compteurs) AS kwh_par_foyer,
       RANK() OVER (ORDER BY mwh / compteurs DESC) AS rang
FROM en_conso
WHERE ile = $ile AND secteur = 'Résidentiel' AND annee = (SELECT an FROM d) AND compteurs > 0
ORDER BY kwh_par_foyer DESC;

-- name: en_secteurs
-- Qui consomme l'électricité de l'île : répartition par secteur, dernière année publiée
WITH d AS (SELECT max(annee) AS an FROM en_conso WHERE ile = $ile)
SELECT secteur, round(sum(mwh) / 1000) AS gwh, round(100 * sum(mwh) / sum(sum(mwh)) OVER (), 1) AS part_pct
FROM en_conso WHERE ile = $ile AND annee = (SELECT an FROM d)
GROUP BY 1 ORDER BY gwh DESC;

-- name: en_qualite
-- Contrôles : heures complètes après correction des fuseaux, totaux horaires contre bilan annuel, part recalculée
SELECT 'Heures distinctes après correction (attendu : ' || (date_diff('hour', min(heure), max(heure)) + 1) || ')' AS etape,
       count(DISTINCT heure)::DOUBLE AS valeur FROM en_horaire WHERE ile = $ile
UNION ALL
SELECT 'Horodatages en double dans le fichier brut', count(*) - count(DISTINCT heure)
FROM en_horaire_brut WHERE ile = $ile
UNION ALL
SELECT 'Décalages horaires annoncés dans le fichier', count(DISTINCT decalage_annonce) FROM en_horaire WHERE ile = $ile
UNION ALL
SELECT 'Heures « estimées » (non validées)', count(*) FILTER (WHERE statut <> 'Validé') FROM en_horaire WHERE ile = $ile
UNION ALL
SELECT 'Écart max. total horaire / bilan annuel (%)',
       round(max(abs(100 * (h.mwh / p.total_mwh - 1))), 1)
FROM (SELECT year(heure) AS annee, sum(total_mw) AS mwh FROM en_horaire WHERE ile = $ile GROUP BY 1) h
JOIN en_part p ON p.ile = $ile AND p.annee = h.annee
UNION ALL
SELECT 'Écart max. part renouvelable recalculée / publiée (pts)', round(max(abs(part_enr - part_enr_publiee)), 2)
FROM en_part WHERE ile = $ile
UNION ALL
SELECT 'Communes reconnues dans la consommation', count(DISTINCT code_insee) FROM en_conso WHERE ile = $ile;

-- name: en_iles
-- Les deux îles côte à côte, dernière année commune : part renouvelable, fossile, CO2 par kWh, pointe, consommation d'un foyer
WITH an AS (SELECT min(m) AS an FROM (SELECT max(annee) AS m FROM en_part GROUP BY ile)),
fos AS (SELECT ile, annee, 100 * sum(mwh) FILTER (WHERE filiere IN ('moteurs_diesel', 'turbines_a_combustion_fioul', 'charbon'))
                           / sum(mwh) AS fossile_pct
        FROM en_annuel GROUP BY ile, annee),
charge AS (SELECT ile, year(heure) AS annee, avg(total_mw) AS moyenne_mw, max(total_mw) AS pointe_mw FROM en_horaire GROUP BY ALL),
-- coût moyen de production : publié pour 2019 seulement, sur les deux îles
cout AS (SELECT ile, year(heure) AS cout_annee, avg(cout_eur_mwh) AS cout_eur_mwh FROM en_horaire
         WHERE cout_eur_mwh IS NOT NULL GROUP BY ile, year(heure) QUALIFY row_number() OVER (PARTITION BY ile ORDER BY cout_annee DESC) = 1),
foyer AS (SELECT ile, 1000 * sum(mwh) / sum(compteurs) AS kwh_par_foyer FROM en_conso
          WHERE secteur = 'Résidentiel' AND compteurs > 0 AND annee = (SELECT max(annee) FROM en_conso) GROUP BY ile)
SELECT p.ile, p.annee, round(p.total_mwh / 1000) AS total_gwh, round(p.part_enr, 1) AS part_enr,
       round(f.fossile_pct, 1) AS fossile_pct, c.kt AS co2_kt, round(1000 * c.kt / p.total_mwh * 1000) AS g_co2_kwh,
       round(t.cout_eur_mwh) AS cout_eur_mwh, t.cout_annee, round(k.pointe_mw) AS pointe_mw, round(k.moyenne_mw) AS moyenne_mw,
       round(o.kwh_par_foyer) AS kwh_par_foyer
FROM en_part p JOIN fos f USING (ile, annee) JOIN en_co2 c USING (ile, annee) JOIN charge k USING (ile, annee)
JOIN cout t USING (ile) JOIN foyer o USING (ile)
WHERE p.annee = (SELECT an FROM an)
ORDER BY p.ile DESC;

-- name: en_iles_part
-- Part renouvelable de chaque île, année par année (bilans validés d'EDF)
SELECT ile, annee, round(part_enr, 1) AS part_enr FROM en_part ORDER BY ile DESC, annee;
