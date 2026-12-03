-- Électricité de La Réunion et de la Martinique : données ouvertes d'EDF (opendata-reunion.edf.fr et opendata.edf.fr),
-- mêmes jeux et mêmes colonnes pour les deux îles. {raw} = dossier des CSV ; les fichiers de la Martinique finissent par _972.
-- en_ile, en_filiere, en_filiere_h, en_saison et en_commune sont créées par le dépôt depuis le domaine (app/domain/energie.py).

-- Production horaire par filière. Piège : à La Réunion, l'horodatage annonce +00:00 jusqu'en 2023, puis +01:00 / +02:00
-- (heure de Paris) en 2024, alors que le pic solaire tombe toujours à midi heure locale. Les heures sont en réalité l'heure
-- locale écrite comme si c'était de l'UTC : on retire le décalage annoncé. En Martinique, le fichier annonce +00:00 partout.
CREATE OR REPLACE TABLE en_horaire_brut AS
SELECT CASE WHEN ends_with(filename, '_972.csv') THEN 'Martinique' ELSE 'La Réunion' END AS ile,
       left(date_heure, 19)::TIMESTAMP - to_hours(substr(date_heure, 21, 2)::INT) AS heure,
       right(date_heure, 6) AS decalage_annonce,
       statut,
       production_totale_mw::DOUBLE AS total_mw,
       thermique_mw::DOUBLE AS thermique_mw,
       bagasse_charbon_mw::DOUBLE AS bagasse_charbon_mw,
       hydraulique_mw::DOUBLE AS hydraulique_mw,
       photovoltaique_mw::DOUBLE AS photovoltaique_mw,
       eolien_mw::DOUBLE AS eolien_mw,
       bioenergies_mw::DOUBLE AS bioenergies_mw,
       cout_moyen_de_production_eur_mwh::DOUBLE AS cout_eur_mwh
FROM read_csv(['{raw}/edf_horaire.csv', '{raw}/edf_horaire_972.csv'], all_varchar = true, union_by_name = true, filename = true);

-- Une ligne par heure : chaque fichier contient un horodatage en double, on n'en garde qu'un
CREATE OR REPLACE TABLE en_horaire AS
SELECT * FROM en_horaire_brut
QUALIFY row_number() OVER (PARTITION BY ile, heure ORDER BY statut DESC, total_mw) = 1;

-- Bilan annuel validé (fichier brut, une ligne par île et par année)
CREATE OR REPLACE TABLE en_annuel_brut AS
SELECT CASE WHEN ends_with(filename, '_972.csv') THEN 'Martinique' ELSE 'La Réunion' END AS ile, *
FROM read_csv(['{raw}/edf_annuel.csv', '{raw}/edf_annuel_972.csv'], union_by_name = true, filename = true);

-- Bilan annuel en format long : une ligne par île, année et filière
-- (colonnes nommées une à une : la géothermie et les liaisons, toujours vides sur les deux îles, sont laissées de côté ;
-- une filière absente d'une île, comme le charbon en Martinique, est vide et ne compte pas)
CREATE OR REPLACE TABLE en_annuel AS
WITH brut AS (
    SELECT ile, annee_prod, COLUMNS(['charbon', 'moteurs_diesel', 'turbines_a_combustion_fioul', 'bioenergie', 'hydraulique',
                                     'solaire_photovoltaique', 'eolien'])::DOUBLE
    FROM en_annuel_brut
)
SELECT b.ile, b.annee_prod AS annee, f.filiere, f.libelle, f.renouvelable, f.ordre, coalesce(b.mwh, 0) AS mwh
FROM (UNPIVOT brut ON COLUMNS(* EXCLUDE (ile, annee_prod)) INTO NAME filiere VALUE mwh) b
JOIN en_filiere f USING (filiere);

-- Part renouvelable recalculée, à comparer à celle qu'EDF publie (contrôle dans en_qualite)
CREATE OR REPLACE TABLE en_part AS
SELECT a.ile, a.annee,
       sum(mwh) AS total_mwh,
       100 * sum(mwh) FILTER (WHERE renouvelable) / sum(mwh) AS part_enr,
       any_value(p.part_enr) AS part_enr_publiee
FROM en_annuel a
JOIN en_annuel_brut p ON p.ile = a.ile AND p.annee_prod = a.annee
GROUP BY a.ile, a.annee;

CREATE OR REPLACE TABLE en_co2 AS
SELECT CASE WHEN ends_with(filename, '_972.csv') THEN 'Martinique' ELSE 'La Réunion' END AS ile,
       annee, emissions_realisees_kt AS kt
FROM read_csv(['{raw}/edf_co2.csv', '{raw}/edf_co2_972.csv'], union_by_name = true, filename = true);

-- Consommation par commune et secteur ; nombre_de_pds = points de livraison (compteurs)
CREATE OR REPLACE TABLE en_conso AS
SELECT m.ile, c.annee, lpad(c.code_insee::VARCHAR, 5, '0') AS code_insee, m.nom, m.hauts, m.region, c.secteur,
       c.consommation_mwh AS mwh, c.nombre_de_pds AS compteurs
FROM read_csv(['{raw}/edf_conso.csv', '{raw}/edf_conso_972.csv'], union_by_name = true) c
JOIN en_commune m ON m.code_insee = lpad(c.code_insee::VARCHAR, 5, '0');
