-- name: mq_immo_kpis
-- Chiffres clés de l'immobilier : ventes retenues, prix médian au m² de la dernière année, et évolution
WITH v AS (SELECT * FROM il_vente WHERE ile = 'Martinique'),
a AS (SELECT min(annee) AS a0, max(annee) AS a1 FROM v)
SELECT a0 AS an_min, a1 AS an_max, count(*) AS ventes,
       median(prix_m2) FILTER (WHERE annee = a1 AND type_bien = 'Appartement') AS m2_appart,
       median(prix_m2) FILTER (WHERE annee = a1 AND type_bien = 'Maison') AS m2_maison,
       median(prix) FILTER (WHERE annee = a1) AS prix_median,
       100 * (median(prix_m2) FILTER (WHERE annee = a1 AND type_bien = 'Appartement')
              / median(prix_m2) FILTER (WHERE annee = a0 AND type_bien = 'Appartement') - 1) AS evol_appart_pct,
       100 * (median(prix_m2) FILTER (WHERE annee = a1 AND type_bien = 'Maison')
              / median(prix_m2) FILTER (WHERE annee = a0 AND type_bien = 'Maison') - 1) AS evol_maison_pct
FROM v, a
GROUP BY a0, a1;

-- name: mq_immo_an
-- Ventes et prix médian au m² chaque année, maisons et appartements
SELECT annee, type_bien, count(*) AS ventes, round(median(prix_m2)) AS prix_m2, round(median(prix)) AS prix_median,
       round(median(surface)) AS surface_mediane
FROM il_vente
WHERE ile = 'Martinique'
GROUP BY ALL
ORDER BY type_bien, annee;

-- name: mq_immo_interco
-- Prix médian au m² et volume de ventes par communauté d'agglomération (ventes pour 1 000 habitants par an)
WITH n AS (SELECT count(DISTINCT annee) AS annees FROM il_vente WHERE ile = 'Martinique'),
pop AS (SELECT zone, sum(pop) AS pop FROM il_commune WHERE ile = 'Martinique' GROUP BY 1)
SELECT c.zone AS interco, any_value(c.zone_ordre) AS ordre, count(*) AS ventes, any_value(pop.pop) AS pop,
       round(median(prix_m2)) AS prix_m2,
       round(median(prix_m2) FILTER (WHERE type_bien = 'Appartement')) AS prix_m2_appart,
       round(median(prix_m2) FILTER (WHERE type_bien = 'Maison')) AS prix_m2_maison,
       round(1000 * count(*) / any_value(n.annees) / any_value(pop.pop), 1) AS ventes_an_1000hab
FROM il_vente v JOIN il_commune c USING (ile, code_insee) JOIN pop USING (zone), n
WHERE ile = 'Martinique'
GROUP BY c.zone
ORDER BY ordre;

-- name: mq_immo_communes
-- Commune par commune : prix médian au m², prix médian d'un bien, ventes, et évolution entre début et fin de période
-- (deux premières années contre deux dernières, pour lisser les petites communes)
WITH a AS (SELECT min(annee) AS a0, max(annee) AS a1 FROM il_vente WHERE ile = 'Martinique')
SELECT c.nom, c.zone AS interco, c.pop, count(*) AS ventes,
       round(median(prix_m2)) AS prix_m2, round(median(prix)) AS prix_median,
       round(100 * count(*) FILTER (WHERE type_bien = 'Appartement') / count(*)) AS part_appart_pct,
       CASE WHEN count(*) FILTER (WHERE annee <= a0 + 1) >= 20 AND count(*) FILTER (WHERE annee >= a1 - 1) >= 20
            THEN round(100 * (median(prix_m2) FILTER (WHERE annee >= a1 - 1)
                              / median(prix_m2) FILTER (WHERE annee <= a0 + 1) - 1), 1) END AS evol_pct
FROM il_vente v JOIN il_commune c USING (ile, code_insee), a
WHERE ile = 'Martinique'
GROUP BY c.nom, c.zone, c.pop
HAVING count(*) >= 10
ORDER BY prix_m2 DESC;

-- name: mq_immo_taille
-- Appartements : prix médian au m² et prix médian selon le nombre de pièces, par communauté d'agglomération
SELECT taille, c.zone AS interco, count(*) AS ventes, round(median(prix_m2)) AS prix_m2, round(median(prix)) AS prix_median,
       round(median(surface)) AS surface_mediane
FROM il_vente v JOIN il_commune c USING (ile, code_insee)
WHERE ile = 'Martinique' AND type_bien = 'Appartement' AND taille IS NOT NULL
GROUP BY ALL
ORDER BY taille, interco;

-- name: mq_kpis
-- Chiffres clés de la commande publique de travaux, pour chaque île (montants comptés une fois par marché)
SELECT ile, min(annee) AS an_min, max(annee) AS an_max,
       count(*) FILTER (WHERE compte_au_total) AS marches,
       count(DISTINCT acheteur_siret) AS acheteurs,
       count(DISTINCT t.entreprise) AS entreprises,
       sum(montant) FILTER (WHERE compte_au_total) / 1e6 AS montant_m,
       median(montant) FILTER (WHERE compte_au_total) AS montant_median,
       100 * sum(montant_part) FILTER (WHERE t.implantation = 'Sur l''île')
           / sum(montant_part) FILTER (WHERE t.implantation <> 'Inconnue') AS part_locale_pct,
       100 * count(*) FILTER (WHERE offres_recues = 1) / count(offres_recues) AS offre_unique_pct,
       median(offres_recues) AS offres_mediane
FROM il_marche m LEFT JOIN il_titulaire t USING (ile, titulaire_siret)
GROUP BY ile
ORDER BY ile DESC;

-- name: mq_par_an
-- Marchés de travaux notifiés chaque année, par tranche de montant (nombre et millions d'euros)
SELECT annee, tranche, tranche_ordre, count(*) AS marches, round(sum(montant) / 1e6, 1) AS montant_m
FROM il_marche
WHERE ile = 'Martinique' AND compte_au_total
GROUP BY ALL
ORDER BY annee, tranche_ordre;

-- name: mq_familles
-- Ce qui est commandé : familles de travaux (code CPV), nombre de marchés, montant total et médian
SELECT f.libelle, f.ordre, count(*) AS marches, round(sum(montant) / 1e6, 1) AS montant_m,
       round(median(montant) / 1000) AS median_k,
       round(100 * count(*) / sum(count(*)) OVER (), 1) AS part_marches_pct
FROM il_marche m JOIN il_famille f USING (famille)
WHERE ile = 'Martinique' AND compte_au_total
GROUP BY ALL
ORDER BY f.ordre;

-- name: mq_acheteurs_type
-- Qui commande : type d'acheteur public, nombre de marchés et montant
SELECT a.type_acheteur, count(*) AS marches, count(DISTINCT acheteur_siret) AS acheteurs,
       round(sum(montant) / 1e6, 1) AS montant_m,
       round(100 * sum(montant) / sum(sum(montant)) OVER (), 1) AS part_montant_pct
FROM il_marche m JOIN il_acheteur a USING (ile, acheteur_siret)
WHERE ile = 'Martinique' AND compte_au_total
GROUP BY ALL
ORDER BY montant_m DESC;

-- name: mq_top_acheteurs
-- Les 15 acheteurs qui notifient le plus de travaux (montant), et leur marché médian
SELECT a.nom, a.type_acheteur, count(*) AS marches, round(sum(montant) / 1e6, 1) AS montant_m,
       round(median(montant) / 1000) AS median_k
FROM il_marche m JOIN il_acheteur a USING (ile, acheteur_siret)
WHERE ile = 'Martinique' AND compte_au_total
GROUP BY ALL
ORDER BY sum(montant) DESC
LIMIT 15;

-- name: mq_concurrence
-- Combien d'entreprises répondent : offres reçues par tranche de montant (format 2022, seul à les publier)
SELECT tranche, tranche_ordre, count(offres_recues) AS marches,
       round(median(offres_recues), 1) AS offres_mediane,
       round(100 * count(*) FILTER (WHERE offres_recues = 1) / count(offres_recues), 1) AS une_offre_pct,
       round(100 * count(*) FILTER (WHERE offres_recues BETWEEN 2 AND 3) / count(offres_recues), 1) AS deux_trois_pct,
       round(100 * count(*) FILTER (WHERE offres_recues >= 4) / count(offres_recues), 1) AS quatre_plus_pct
FROM il_marche
WHERE ile = 'Martinique' AND offres_recues BETWEEN 1 AND 200
GROUP BY ALL
ORDER BY tranche_ordre;

-- name: mq_top_titulaires
-- Les 15 entreprises qui remportent le plus de montant ; un plafond partagé entre plusieurs titulaires est réparti
WITH t AS (
    SELECT e.entreprise, any_value(e.nom) AS nom, any_value(e.categorie) AS categorie,
           arg_max(e.implantation, m.montant_part) AS implantation, count(*) AS marches, sum(m.montant_part) AS montant
    FROM il_marche m JOIN il_titulaire e USING (ile, titulaire_siret)
    WHERE ile = 'Martinique'
    GROUP BY 1
)
SELECT rank() OVER (ORDER BY montant DESC) AS rang, nom, categorie, implantation, marches,
       round(montant / 1e6, 1) AS montant_m,
       round(100 * montant / sum(montant) OVER (), 1) AS part_pct
FROM t
QUALIFY rang <= 15
ORDER BY rang;

-- name: mq_taille
-- Taille et implantation des entreprises titulaires : nombre de marchés et part du montant
SELECT e.categorie, e.implantation, count(*) AS marches, count(DISTINCT e.entreprise) AS entreprises,
       round(sum(montant_part) / 1e6, 1) AS montant_m,
       round(100 * sum(montant_part) / sum(sum(montant_part)) OVER (), 1) AS part_montant_pct
FROM il_marche m JOIN il_titulaire e USING (ile, titulaire_siret)
WHERE ile = 'Martinique'
GROUP BY e.categorie, e.implantation
ORDER BY CASE e.categorie WHEN 'PME' THEN 1 WHEN 'ETI' THEN 2 WHEN 'GE' THEN 3 ELSE 4 END, e.implantation;

-- name: mq_hors_norme_q
-- Les contrats globaux de plus de 100 M€, mis à part : qui, quoi, combien
SELECT DISTINCT annee, a.nom AS acheteur, coalesce(e.nom, '–') AS titulaire, objet, round(montant / 1e6, 1) AS montant_m
FROM il_hors_norme h JOIN il_acheteur a USING (ile, acheteur_siret) LEFT JOIN il_titulaire e USING (ile, titulaire_siret)
WHERE ile = 'Martinique'
ORDER BY montant_m DESC;

-- name: mq_qualite
-- Du brut au retenu : ce que chaque règle de nettoyage retire (Martinique)
SELECT 'Mutations DVF (ventes avec au moins un local)' AS etape, count(*) AS valeur FROM il_mutation WHERE ile = 'Martinique'
UNION ALL SELECT 'Ventes de plusieurs logements ou avec un local commercial', count(*) FROM il_mutation
    WHERE ile = 'Martinique' AND (nb_logements <> 1 OR nb_locaux > 0)
UNION ALL SELECT 'Surface ou prix au m² hors bornes', count(*) FROM il_mutation
    WHERE ile = 'Martinique' AND nb_logements = 1 AND nb_locaux = 0
      AND id_mutation NOT IN (SELECT id_mutation FROM il_vente)
UNION ALL SELECT 'Ventes retenues pour le prix au m²', count(*) FROM il_vente WHERE ile = 'Martinique'
UNION ALL SELECT 'Lignes brutes de marchés (deux formats DECP)', count(*) FROM il_attribution_brut WHERE ile = 'Martinique'
UNION ALL SELECT 'Hors 2019 à aujourd''hui, sans date ou moins de 1 000 €', count(*) FROM il_attribution_brut
    WHERE ile = 'Martinique' AND (date_notification IS NULL OR date_notification NOT BETWEEN DATE '2019-01-01' AND current_date OR montant < 1000)
UNION ALL SELECT 'Doublons et marchés subséquents qui répètent un plafond', (SELECT count(*) FROM il_attribution_brut
    WHERE ile = 'Martinique' AND date_notification BETWEEN DATE '2019-01-01' AND current_date AND montant >= 1000)
    - (SELECT count(*) FROM il_attribution WHERE ile = 'Martinique')
UNION ALL SELECT 'Attributions retenues', count(*) FROM il_attribution WHERE ile = 'Martinique'
UNION ALL SELECT 'Contrats globaux de plus de 100 M€, mis à part', count(*) FROM il_hors_norme WHERE ile = 'Martinique'
UNION ALL SELECT 'Marchés comptés une fois (plafonds partagés regroupés)', count(*) FROM il_marche WHERE ile = 'Martinique' AND compte_au_total
UNION ALL SELECT 'Titulaires trouvés dans SIRENE (%)', round(100 * count(*) FILTER (WHERE nom <> 'Non trouvé dans SIRENE') / count(*), 1)
    FROM il_titulaire WHERE ile = 'Martinique'
UNION ALL SELECT 'Acheteurs distincts', count(*) FROM il_acheteur WHERE ile = 'Martinique';
