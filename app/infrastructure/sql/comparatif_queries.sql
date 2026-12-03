-- name: cp_portrait
-- Les deux îles en bref : communes, population légale, superficie et densité
SELECT ile, count(*) AS communes, sum(pop) AS pop, round(sum(km2)) AS km2, round(sum(pop) / sum(km2)) AS densite
FROM il_commune
GROUP BY ile
ORDER BY ile DESC;

-- name: cp_immo
-- Immobilier, mêmes règles des deux côtés : volume de ventes, prix médians et évolution sur la période
WITH a AS (SELECT min(annee) AS a0, max(annee) AS a1 FROM il_vente),
n AS (SELECT count(DISTINCT annee) AS annees FROM il_vente),
pop AS (SELECT ile, sum(pop) AS pop FROM il_commune GROUP BY 1)
SELECT v.ile, any_value(a0) AS an_min, any_value(a1) AS an_max, count(*) AS ventes,
       round(1000 * count(*) / any_value(n.annees) / any_value(pop.pop), 1) AS ventes_an_1000hab,
       round(median(prix_m2) FILTER (WHERE type_bien = 'Appartement' AND annee = a1)) AS m2_appart,
       round(median(prix_m2) FILTER (WHERE type_bien = 'Maison' AND annee = a1)) AS m2_maison,
       round(median(prix) FILTER (WHERE annee = a1)) AS prix_median,
       round(median(prix) FILTER (WHERE type_bien = 'Maison' AND annee = a1)) AS prix_maison,
       round(median(prix) FILTER (WHERE type_bien = 'Appartement' AND annee = a1)) AS prix_appart,
       round(median(surface) FILTER (WHERE type_bien = 'Maison')) AS surface_maison,
       round(100 * count(*) FILTER (WHERE type_bien = 'Appartement') / count(*)) AS part_appart_pct,
       round(100 * (median(prix_m2) FILTER (WHERE type_bien = 'Appartement' AND annee = a1)
                    / median(prix_m2) FILTER (WHERE type_bien = 'Appartement' AND annee = a0) - 1), 1) AS evol_appart_pct,
       round(100 * (median(prix_m2) FILTER (WHERE type_bien = 'Maison' AND annee = a1)
                    / median(prix_m2) FILTER (WHERE type_bien = 'Maison' AND annee = a0) - 1), 1) AS evol_maison_pct
FROM il_vente v JOIN pop USING (ile), a, n
GROUP BY v.ile
ORDER BY v.ile DESC;

-- name: cp_immo_an
-- Prix médian au m² chaque année, par île et par type de bien
SELECT ile, type_bien, annee, count(*) AS ventes, round(median(prix_m2)) AS prix_m2
FROM il_vente
GROUP BY ALL
ORDER BY ile DESC, type_bien, annee;

-- name: cp_zones
-- Prix médian au m² par zone : agglomérations de Martinique, micro-régions de La Réunion
SELECT ile, c.zone, any_value(c.zone_ordre) AS ordre, count(*) AS ventes, round(median(prix_m2)) AS prix_m2
FROM il_vente v JOIN il_commune c USING (ile, code_insee)
GROUP BY ile, c.zone
ORDER BY ile DESC, prix_m2 DESC;

-- name: cp_communes
-- Les communes des deux îles classées ensemble par prix médian au m² (au moins 30 ventes sur la période)
SELECT ile, c.nom, count(*) AS ventes, round(median(prix_m2)) AS prix_m2, round(median(prix)) AS prix_median,
       rank() OVER (ORDER BY median(prix_m2) DESC) AS rang
FROM il_vente v JOIN il_commune c USING (ile, code_insee)
GROUP BY ile, c.nom
HAVING count(*) >= 30
ORDER BY rang;

-- name: cp_taille
-- Appartements : prix médian de vente selon le nombre de pièces, sur chaque île
SELECT ile, taille, count(*) AS ventes, round(median(prix)) AS prix_median, round(median(surface)) AS surface_mediane,
       round(median(prix_m2)) AS prix_m2
FROM il_vente
WHERE type_bien = 'Appartement' AND taille IS NOT NULL
GROUP BY ALL
ORDER BY ile DESC, taille;

-- name: cp_commande
-- Commande publique de travaux, mêmes règles des deux côtés : volume, montant par habitant (2024-2025, années
-- publiées au nouveau format sur les deux îles), concurrence, part locale, concentration
WITH pop AS (SELECT ile, sum(pop) AS pop FROM il_commune GROUP BY 1),
ent AS (
    SELECT ile, entreprise, sum(montant_part) AS montant FROM il_marche JOIN il_titulaire USING (ile, titulaire_siret) GROUP BY 1, 2
), top10 AS (
    SELECT ile, sum(montant) FILTER (WHERE rang <= 10) / sum(montant) AS part
    FROM (SELECT *, row_number() OVER (PARTITION BY ile ORDER BY montant DESC) AS rang FROM ent) GROUP BY 1
), ach AS (
    SELECT ile, max(montant) / sum(montant) AS part
    FROM (SELECT ile, acheteur_siret, sum(montant) AS montant FROM il_marche WHERE compte_au_total GROUP BY 1, 2) GROUP BY 1
)
SELECT m.ile, count(*) FILTER (WHERE compte_au_total) AS marches,
       round(sum(montant) FILTER (WHERE compte_au_total) / 1e6) AS montant_m,
       round(sum(montant) FILTER (WHERE compte_au_total AND annee BETWEEN 2024 AND 2025) / 2 / any_value(pop.pop)) AS euros_hab_an,
       round(1000 * count(*) FILTER (WHERE compte_au_total AND annee BETWEEN 2024 AND 2025) / 2 / any_value(pop.pop), 2) AS marches_an_1000hab,
       round(median(montant) FILTER (WHERE compte_au_total) / 1000) AS median_k,
       round(100 * count(*) FILTER (WHERE offres_recues = 1) / count(offres_recues), 1) AS offre_unique_pct,
       median(offres_recues) AS offres_mediane,
       round(100 * sum(montant_part) FILTER (WHERE t.implantation = 'Sur l''île')
             / sum(montant_part) FILTER (WHERE t.implantation <> 'Inconnue'), 1) AS part_locale_pct,
       round(100 * sum(montant_part) FILTER (WHERE t.categorie = 'PME') / sum(montant_part), 1) AS part_pme_pct,
       count(DISTINCT acheteur_siret) AS acheteurs, count(DISTINCT t.entreprise) AS entreprises,
       round(100 * any_value(top10.part), 1) AS part_top10_pct,
       round(100 * any_value(ach.part), 1) AS part_premier_acheteur_pct
FROM il_marche m LEFT JOIN il_titulaire t USING (ile, titulaire_siret)
JOIN pop USING (ile) JOIN top10 USING (ile) JOIN ach USING (ile)
GROUP BY m.ile
ORDER BY m.ile DESC;

-- name: cp_acheteurs
-- Qui commande, en part du montant : la CTM de Martinique est rangée avec la Région et le Département de La Réunion
SELECT ile, CASE WHEN type_acheteur IN ('Région et Département', 'Collectivité territoriale (CTM)')
                 THEN 'Région, Département ou CTM' ELSE type_acheteur END AS type_acheteur,
       count(*) AS marches, round(100 * sum(montant) / sum(sum(montant)) OVER (PARTITION BY ile), 1) AS part_montant_pct
FROM il_marche m JOIN il_acheteur a USING (ile, acheteur_siret)
WHERE compte_au_total
GROUP BY 1, 2
ORDER BY ile DESC, part_montant_pct DESC;

-- name: cp_concurrence
-- Part des marchés qui n'ont reçu qu'une seule offre, par tranche de montant (marchés publiés depuis 2024)
SELECT ile, tranche, tranche_ordre, count(offres_recues) AS marches,
       round(100 * count(*) FILTER (WHERE offres_recues = 1) / count(offres_recues), 1) AS une_offre_pct
FROM il_marche
WHERE offres_recues BETWEEN 1 AND 200
GROUP BY ALL
ORDER BY ile DESC, tranche_ordre;

-- name: cp_familles
-- Ce qui est commandé : part de chaque famille de travaux dans le montant notifié, sur chaque île
SELECT ile, f.libelle, f.ordre, count(*) AS marches,
       round(100 * sum(montant) / sum(sum(montant)) OVER (PARTITION BY ile), 1) AS part_montant_pct
FROM il_marche m JOIN il_famille f USING (famille)
WHERE compte_au_total
GROUP BY ile, f.libelle, f.ordre
ORDER BY ile DESC, f.ordre;

-- name: cp_loyers
-- Loyer d'annonce 2025 par type de bien : moyenne des communes pondérée par leur population (un habitant, une voix),
-- commune la moins chère et la plus chère, part de la population dont la commune a assez d'annonces pour sa propre estimation
SELECT ile, segment, any_value(surface_ref) AS surface_ref,
       round(sum(loyer_m2 * pop) / sum(pop), 1) AS loyer_m2,
       round(sum(loyer_m2 * pop) / sum(pop) * any_value(surface_ref)) AS loyer_mois,
       round(min(loyer_m2), 1) AS min_m2, arg_min(nom, loyer_m2) AS min_nom,
       round(max(loyer_m2), 1) AS max_m2, arg_max(nom, loyer_m2) AS max_nom,
       sum(annonces) AS annonces,
       round(100 * sum(pop) FILTER (WHERE NOT maille) / sum(pop)) AS pop_estimee_pct
FROM il_loyer
GROUP BY ile, segment
ORDER BY ile DESC, segment;

-- name: cp_loyers_zones
-- Par zone : loyer d'un appartement (pondéré par la population), prix d'achat médian au m² d'un appartement
-- sur la période, et rendement locatif brut = loyer mensuel × 12 / prix d'achat (avant charges, taxes et vacance)
WITH loyer AS (
    SELECT ile, zone, any_value(zone_ordre) AS zone_ordre, sum(loyer_m2 * pop) / sum(pop) AS loyer_m2
    FROM il_loyer WHERE segment = 'app' GROUP BY ile, zone),
achat AS (
    SELECT v.ile, c.zone, median(v.prix_m2) AS prix_m2, count(*) AS ventes
    FROM il_vente v JOIN il_commune c USING (ile, code_insee)
    WHERE v.type_bien = 'Appartement' GROUP BY v.ile, c.zone)
SELECT ile, zone, round(loyer_m2, 1) AS loyer_m2, round(prix_m2) AS prix_m2, ventes,
       round(100 * 12 * loyer_m2 / prix_m2, 1) AS rendement_pct
FROM loyer JOIN achat USING (ile, zone)
ORDER BY ile DESC, zone_ordre;

-- name: cp_loyers_communes
-- Par commune d'au moins 30 ventes d'appartements : même calcul, pour voir où le loyer rapporte le plus
WITH achat AS (
    SELECT ile, code_insee, median(prix_m2) AS prix_m2, count(*) AS ventes
    FROM il_vente WHERE type_bien = 'Appartement' GROUP BY ALL HAVING count(*) >= 30)
SELECT l.ile, l.nom, round(l.loyer_m2, 1) AS loyer_m2, round(a.prix_m2) AS prix_m2, a.ventes, l.maille,
       round(100 * 12 * l.loyer_m2 / a.prix_m2, 1) AS rendement_pct
FROM il_loyer l JOIN achat a USING (ile, code_insee)
WHERE l.segment = 'app'
ORDER BY rendement_pct DESC;

-- name: cp_rendement
-- Pour toute l'île : loyer d'un appartement (pondéré par la population) rapporté au prix d'achat médian d'un appartement
WITH loyer AS (SELECT ile, sum(loyer_m2 * pop) / sum(pop) AS loyer_m2 FROM il_loyer WHERE segment = 'app' GROUP BY ile),
achat AS (SELECT ile, median(prix_m2) AS prix_m2 FROM il_vente WHERE type_bien = 'Appartement' GROUP BY ile)
SELECT ile, round(loyer_m2, 1) AS loyer_m2, round(prix_m2) AS prix_m2, round(100 * 12 * loyer_m2 / prix_m2, 1) AS rendement_pct,
       round(prix_m2 / loyer_m2 / 12, 1) AS annees_loyer
FROM loyer JOIN achat USING (ile)
ORDER BY ile DESC;
