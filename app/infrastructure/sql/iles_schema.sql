-- Martinique et La Réunion : ventes immobilières (DVF) et commande publique de travaux (DECP + SIRENE), mêmes règles
-- pour les deux îles, une colonne « ile » partout. {raw} = dossier des CSV.
-- il_ile, il_zone, il_famille, il_famille_cpv, il_tranche et il_type_acheteur sont créées par le dépôt depuis le domaine
-- (app/domain/iles.py et app/domain/btp.py).

-- Communes : population légale la plus récente, superficie et zone (agglomération en Martinique, micro-région à La Réunion)
CREATE OR REPLACE TABLE il_commune AS
SELECT z.ile, CAST(c.code AS VARCHAR) AS code_insee, c.nom, z.zone, z.ordre AS zone_ordre,
       c.population AS pop, c.surface / 100 AS km2
FROM read_csv(['{raw}/communes_972.csv', '{raw}/communes_974.csv'], header = true, types = {'code': 'VARCHAR'}) c
JOIN il_zone z ON z.code_insee = c.code;

-- DVF : une ligne par local vendu. Une vente de maison avec garage fait deux lignes sous la même mutation, avec le prix
-- total répété ; un même logement peut aussi revenir sur plusieurs lignes (une par parcelle ou nature de culture).
-- On regroupe par mutation et on compte les logements distincts (parcelle, lot, type, surface), comme la carte des prix
-- (dvf_carte.py) : la carte et les tableaux retiennent ainsi exactement les mêmes ventes.
CREATE OR REPLACE TABLE il_mutation AS
SELECT i.ile, id_mutation, min(CAST(date_mutation AS DATE)) AS date_mut,
       year(min(CAST(date_mutation AS DATE))) AS annee,
       any_value(nature_mutation) <> 'Vente' AS neuf,
       any_value(code_commune) AS code_insee, max(CAST(nb_communes AS INT)) AS nb_communes,  -- terrains compris
       max(CAST(valeur_fonciere AS DOUBLE)) AS prix,
       count(DISTINCT CASE WHEN type_local IN ('Maison', 'Appartement')
             THEN concat_ws('|', id_parcelle, lot1_numero, type_local, surface_reelle_bati) END) AS nb_logements,
       count(*) FILTER (WHERE type_local LIKE 'Local%') AS nb_locaux,
       max(type_local) FILTER (WHERE type_local IN ('Maison', 'Appartement')) AS type_bien,
       max(CAST(surface_reelle_bati AS DOUBLE)) FILTER (WHERE type_local IN ('Maison', 'Appartement')) AS surface,
       max(CAST(nombre_pieces_principales AS INT)) FILTER (WHERE type_local IN ('Maison', 'Appartement')) AS pieces
FROM read_csv(['{raw}/dvf_972.csv', '{raw}/dvf_974.csv'], header = true, all_varchar = true) d
JOIN il_ile i ON starts_with(d.code_commune, i.dep)
GROUP BY i.ile, id_mutation;

-- Ventes retenues pour le prix au m² : un seul logement, dans une seule commune, aucun local commercial, au moins une pièce,
-- surface de 15 à 400 m² et prix de 500 à 12 000 €/m² (au-delà : terrain compris, erreur de saisie ou vente entre proches).
CREATE OR REPLACE TABLE il_vente AS
SELECT m.*, m.prix / m.surface AS prix_m2,
       CASE WHEN m.pieces >= 5 THEN 'T5 et plus' ELSE 'T' || m.pieces END AS taille
FROM il_mutation m
WHERE nb_logements = 1 AND nb_communes = 1 AND nb_locaux = 0 AND pieces >= 1
  AND surface BETWEEN {surface_min} AND {surface_max}
  AND prix / surface BETWEEN {prix_m2_min} AND {prix_m2_max};

-- Loyers 2025 (carte des loyers, ANIL) : loyer d'annonce prédit au m², charges comprises, pour un bien de référence
-- (appartement 52 m², T1-T2 37 m², T3 et plus 72 m², maison 92 m²). Ce n'est pas une médiane. Quand la commune compte trop
-- peu d'annonces, l'ANIL estime sur un groupe de communes voisines (maille = true) : le chiffre est alors moins sûr.
CREATE OR REPLACE TABLE il_loyer AS
SELECT c.ile, c.code_insee, c.nom, c.zone, c.zone_ordre, c.pop, l.segment, l.surface_ref,
       l.loyer_m2, l.bas_m2, l.haut_m2, l.annonces, l.maille = 1 AS maille
FROM read_csv('{raw}/loyers_iles.csv', header = true, types = {'code': 'VARCHAR'}) l
JOIN il_commune c ON c.code_insee = l.code;

-- Répertoire SIRENE des deux îles : nom, taille et implantation de chaque titulaire et de chaque acheteur.
-- La recherche est plein texte : une réponse dont le SIREN n'est pas le début du SIRET cherché est une autre entreprise.
-- Un groupe national qui travaille sur les deux îles figure dans les deux fichiers : gardé une fois.
CREATE OR REPLACE TABLE il_sirene AS
SELECT siret, siren, nom, categorie, nature_juridique, cp_etablissement, naf, section
FROM read_csv(['{raw}/sirene_decp_972.csv', '{raw}/sirene_decp.csv'], all_varchar = true, union_by_name = true)
WHERE siren = left(siret, 9)
QUALIFY row_number() OVER (PARTITION BY siret ORDER BY siret) = 1;

-- Les marchés de travaux des deux îles, deux formats réglementaires empilés : nature ramenée à trois valeurs,
-- zéro de tête des SIRET rétabli, procédures négociées regroupées.
CREATE OR REPLACE TABLE il_attribution_brut AS
WITH brut AS (
    SELECT 'Martinique' AS ile, '2019' AS format, * FROM read_csv('{raw}/decp_arrete2019_972.csv', delim = ';', header = true, all_varchar = true)
    UNION ALL BY NAME
    SELECT 'Martinique' AS ile, '2022' AS format, * FROM read_csv('{raw}/decp_arrete2022_972.csv', delim = ';', header = true, all_varchar = true)
    UNION ALL BY NAME
    SELECT 'La Réunion' AS ile, '2019' AS format, * FROM read_csv('{raw}/decp_arrete2019.csv', delim = ';', header = true, all_varchar = true)
    UNION ALL BY NAME
    SELECT 'La Réunion' AS ile, '2022' AS format, * FROM read_csv('{raw}/decp_arrete2022.csv', delim = ';', header = true, all_varchar = true)
)
SELECT ile, format, trim(id) AS id_marche, lpad(trim(acheteur_id), 14, '0') AS acheteur_siret,
       CASE WHEN titulaire_typeidentifiant_1 = 'SIRET' THEN lpad(trim(titulaire_id_1), 14, '0') END AS titulaire_siret,
       CASE upper(replace(nature, 'É', 'E')) WHEN 'MARCHE' THEN 'Marché' WHEN 'ACCORD-CADRE' THEN 'Accord-cadre'
            ELSE 'Marché subséquent' END AS nature,
       trim(objet) AS objet, left(codecpv, 8) AS cpv,
       CASE WHEN procedure ILIKE '%sans publicité%' THEN 'Sans publicité ni mise en concurrence'
            WHEN procedure ILIKE '%négoci%' THEN 'Procédure avec négociation'
            ELSE procedure END AS procedure,
       try_cast(datenotification AS DATE) AS date_notification, try_cast(montant AS DOUBLE) AS montant,
       try_cast(offresrecues AS INT) AS offres_recues
FROM brut;

-- Une ligne par attribution : doublons exacts, dates hors 2019 à aujourd'hui et montants de moins de 1 000 € retirés.
-- Plafonds répétés : la CTM publie chaque marché subséquent avec le plafond de son accord-cadre (le même marché de
-- voirie à 32 M€ apparaît quatre fois en 2024). Un marché subséquent qui répète l'objet, le titulaire et le montant
-- d'un précédent n'est compté qu'une fois, à sa première date. La règle vaut pour les deux îles.
CREATE OR REPLACE TABLE il_attribution AS
SELECT a.*, year(date_notification) AS annee, coalesce(f.famille, 'generique') AS famille
FROM il_attribution_brut a
LEFT JOIN il_famille_cpv f ON f.prefixe = left(a.cpv, 4)
WHERE date_notification BETWEEN DATE '2019-01-01' AND current_date
  AND montant >= 1000
QUALIFY row_number() OVER (PARTITION BY ile, acheteur_siret, id_marche, titulaire_siret, montant, date_notification
                           ORDER BY format DESC) = 1
    AND (a.nature <> 'Marché subséquent'
         OR row_number() OVER (PARTITION BY ile, acheteur_siret, a.nature, objet, titulaire_siret, montant
                               ORDER BY date_notification, format DESC) = 1);

-- Plafond d'accord-cadre partagé entre plusieurs titulaires : compté une fois au total, réparti à parts égales
CREATE OR REPLACE TABLE il_marche AS
SELECT *, count(*) OVER (PARTITION BY ile, acheteur_siret, objet, date_notification, montant) AS nb_attributaires,
       montant / count(*) OVER (PARTITION BY ile, acheteur_siret, objet, date_notification, montant) AS montant_part,
       row_number() OVER (PARTITION BY ile, acheteur_siret, objet, date_notification, montant ORDER BY titulaire_siret) = 1 AS compte_au_total,
       t.libelle AS tranche, t.ordre AS tranche_ordre
FROM il_attribution
JOIN il_tranche t ON montant >= t.borne_basse AND (t.borne_haute IS NULL OR montant < t.borne_haute)
WHERE montant < {hors_norme};

-- Contrats globaux de plus de 100 M€ : montrés à part, retirés des totaux et des classements
CREATE OR REPLACE TABLE il_hors_norme AS
SELECT * FROM il_attribution WHERE montant >= {hors_norme};

-- Acheteurs : nom et type lus dans SIRENE (en Martinique, la Collectivité territoriale tient lieu de Région et de Département)
CREATE OR REPLACE TABLE il_acheteur AS
SELECT m.ile, m.acheteur_siret, coalesce(any_value(s.nom), 'SIRET ' || m.acheteur_siret) AS nom,
       coalesce(arg_min(t.libelle, t.ordre), 'Autres ou inconnus') AS type_acheteur
FROM (SELECT DISTINCT ile, acheteur_siret FROM il_attribution) m
LEFT JOIN il_sirene s ON s.siret = m.acheteur_siret
LEFT JOIN il_type_acheteur t ON t.ile = m.ile AND starts_with(s.nature_juridique, t.prefixe)
GROUP BY m.ile, m.acheteur_siret;

-- Titulaires : un entrepreneur individuel n'est jamais nommé ; l'implantation est celle de l'établissement signataire,
-- comparée à l'île où le marché est exécuté
CREATE OR REPLACE TABLE il_titulaire AS
SELECT DISTINCT m.ile, m.titulaire_siret, coalesce(s.siren, m.titulaire_siret) AS entreprise,
       coalesce(s.nom, 'Non trouvé dans SIRENE') AS nom,
       coalesce(s.categorie, 'Inconnue') AS categorie,
       CASE WHEN s.cp_etablissement IS NULL THEN 'Inconnue'
            WHEN starts_with(s.cp_etablissement, i.dep) THEN 'Sur l''île' ELSE 'Hors de l''île' END AS implantation
FROM il_attribution m JOIN il_ile i USING (ile) LEFT JOIN il_sirene s ON s.siret = m.titulaire_siret
WHERE m.titulaire_siret IS NOT NULL;
