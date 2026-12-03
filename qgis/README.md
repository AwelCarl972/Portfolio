# Cartes QGIS : La Réunion et Martinique

Trois cartes, chacune pour les deux îles, qui montrent chacune une famille de techniques SIG :

| Carte | Ce qu'elle montre | Technique |
|---|---|---|
| [Copropriétés et zones inondables](#1-copropriétés-et-zones-inondables) | combien d'immeubles sont exposés, et qui les gère | **vecteur** : jointure spatiale (sélection par localisation) |
| [La pluie](#2-la-pluie) | la pluie annuelle moyenne sur toute l'île, à partir des stations | **raster** : interpolation, isolignes, ombrage du relief |
| [Centrales et réseau 63 kV](#3-centrales-électriques-et-réseau-63-kv) | où l'électricité est produite et comment elle circule | **cartographie thématique** : symboles proportionnels, styles par règles, relief teinté |

Les tutoriels pas à pas sont plus bas : [copropriétés](#tutoriel--refaire-la-carte-de-la-réunion-à-la-main), puis
[pluie et électricité](#tutoriel-raster--la-pluie-et-le-relief).

## 1. Copropriétés et zones inondables

![Carte de La Réunion](export/reunion/carte-coproprietes-inondation.png)

![Carte de la Martinique](export/martinique/carte-coproprietes-inondation.png)

**La question.** Combien de copropriétés de chaque île sont construites en zone inondable, et qui les gère ? C'est une
question de syndic (travaux, assurance, plan pluriannuel), de bailleur et de collectivité. Elle demande de croiser
deux sources qui n'ont rien en commun, sauf leur position sur la carte : c'est exactement ce que fait un SIG.

**Ce que disent les cartes.**

*La Réunion.* Sur les 2 220 copropriétés immatriculées à La Réunion, 1 185 se trouvent dans les
territoires où l'État a cartographié le risque d'inondation. Parmi elles, **191 copropriétés, soit 11 057 lots, ont leur
adresse en zone inondable** (crue centennale ou submersion marine), une sur six. **74 n'ont aucun syndic connu au
registre**, soit près de quatre sur dix : personne d'identifié pour lancer les travaux, déclarer un sinistre ou
préparer le plan pluriannuel. Saint-Paul en compte le plus (79, autour de l'étang et de la ravine), devant Saint-Denis
(49) et Saint-André (35).

*La Martinique.* L'État n'y a cartographié qu'un seul territoire, l'agglomération de Fort-de-France et du Lamentin,
où se trouvent 465 des 1 104 copropriétés. **37 copropriétés (1 103 lots) ont leur adresse en zone inondable**, une
sur douze, presque toutes à Fort-de-France (35). **20 n'ont aucun syndic connu**, plus de la moitié. Sur toute l'île,
54 % des copropriétés immatriculées n'ont pas de syndic connu au registre, contre 40 % à La Réunion.

**Comparer les deux îles honnêtement.** La part en zone inondable n'est pas comparable telle quelle : à La Réunion, les
territoires étudiés couvrent plusieurs villes et la moitié des copropriétés ; en Martinique, une seule agglomération.
Ce qui se compare, c'est la part sans syndic, qui ne dépend pas de la cartographie du risque.

## 2. La pluie

![Pluie à La Réunion](export/reunion/carte-pluie.png)

![Pluie en Martinique](export/martinique/carte-pluie.png)

**Ce que disent les cartes.** À La Réunion, la pluie annuelle moyenne (1991-2020) va de **481 mm** à Kélonia, sur la
côte ouest, à **10 601 mm** dans les hauts de Sainte-Rose : **22 fois plus**. Les alizés arrivent de l'est, se
heurtent au relief et y déversent leur eau ; l'ouest, sous le vent, reste sec. En Martinique, l'écart est bien plus
faible, de **1 104 mm** à Trinité-Caravel à **4 683 mm** au Morne-Rouge, au pied de la montagne Pelée : **4 fois
plus**. Les deux îles sont dessinées avec les mêmes classes de couleur, pour pouvoir les comparer d'un coup d'œil.

## 3. Centrales électriques et réseau 63 kV

![Électricité à La Réunion](export/reunion/carte-electricite.png)

![Électricité en Martinique](export/martinique/carte-electricite.png)

**Ce que disent les cartes.** À La Réunion, les grosses centrales sont sur la côte : thermique au bioliquide au Port
et à Saint-Pierre, bagasse et bois au Gol et à Bois-Rouge, et l'hydraulique (136 MW) à l'est, exactement là où la
carte de la pluie est la plus foncée. En Martinique, deux centrales au fioul, Bellefontaine et la Pointe des
Carrières, portent **76 %** de la puissance recensée, et il n'y a aucune centrale hydraulique. Les deux cartes se
lisent ensemble : c'est la pluie qui explique où sont les barrages.

Les puissances sont celles déclarées dans OpenStreetMap, qui ne recense pas les toitures solaires. À La Réunion, une
vingtaine de petits segments de la Plaine des Cafres, étiquetés 63 kV mais reliés à aucun poste ni à aucune autre
ligne, ont été écartés : c'est vraisemblablement du réseau de distribution mal étiqueté.

## Le dossier

Le dossier contient :

| Fichier | Rôle |
|---|---|
| `coproprietes-inondation-*.qgz`, `pluie-*.qgz`, `electricite-*.qgz` | Les projets QGIS, un par carte et par île : double-cliquez pour les ouvrir |
| `donnees/reunion/`, `donnees/martinique/` | Les données brutes (GeoJSON, météo, extrait OpenStreetMap), un GeoPackage par île avec toutes les couches vecteur reprojetées, et les rasters (`relief.tif`, `ombrage.tif`, `pluie_idw.tif`) |
| `donnees/relief/` | Les dalles de relief Copernicus brutes (non versionnées : adresses au chapitre 10) |
| `export/reunion/`, `export/martinique/` | Les cartes en PNG et en PDF, et les chiffres (`chiffres.json`, `chiffres-relief.json`) |
| `preparer_coproprietes.py` | Télécharge les copropriétés et les communes d'un département (`974`, `972`...) |
| `preparer_climat_energie.py` | Calcule la pluie normale par station et prépare les couches électriques |
| `construire_carte.py` | La carte des copropriétés en PyQGIS, en une commande par île (à lancer en premier : elle crée le GeoPackage) |
| `construire_cartes_relief.py` | Les cartes pluie et électricité en PyQGIS, en une commande par île |

---

# Tutoriel : refaire la carte de La Réunion à la main

Le tutoriel suit La Réunion. Pour la Martinique, la démarche est la même ; les différences sont réunies à la fin.

Comptez deux à trois heures la première fois. Chaque étape explique **ce qu'on fait** et **pourquoi**, parce que ce
sont les « pourquoi » qu'on vous demandera en entretien.

## 0. Les quatre notions à avoir en tête

1. **Couche.** Une carte SIG est un empilement de couches, comme des calques. Chaque couche est une table (comme en
   SQL) dont chaque ligne a en plus une **géométrie** : un point (une copropriété), une ligne (une route) ou un
   polygone (une commune, une zone inondable). Vous connaissez déjà la moitié du métier : les attributs, c'est du
   tableau.
2. **Vecteur ou raster.** Les couches vecteur sont faites de points, lignes et polygones. Les rasters sont des
   images (photo aérienne, relief), une valeur par pixel. Ici, tout est vecteur.
3. **Système de coordonnées (SCR, ou CRS en anglais).** C'est la façon de passer de la Terre ronde à la carte plate.
   Les données du web arrivent en **WGS84 (EPSG:4326)**, en degrés : parfait pour un GPS, mais on ne peut pas y
   mesurer des distances ou des surfaces en mètres. À La Réunion, le système officiel est le **RGR92 / UTM zone 40S
   (EPSG:2975)**, en mètres. Règle de base : on travaille toujours en système métrique local.
4. **Requête spatiale.** C'est le cœur du SIG : une jointure dont la condition n'est pas `a.id = b.id` mais « le
   point est dans le polygone ». En SQL spatial (PostGIS ou DuckDB spatial), ça s'écrit `ST_Intersects(a.geom, b.geom)`.

## 1. Récupérer les données

Toutes sont publiques et gratuites. Elles sont déjà dans `donnees/reunion/`, mais voici d'où elles viennent :

- **Communes** : `https://geo.api.gouv.fr/communes?codeDepartement=974&format=geojson&geometry=contour&fields=nom,code,population`
  (API Géo de l'État, contours de l'IGN). Ouvrez l'adresse dans le navigateur et enregistrez la page en `.geojson`.
- **Copropriétés** : le registre national d'immatriculation des copropriétés, sur data.gouv.fr. Le fichier national
  pèse 450 Mo ; on a interrogé l'API tabulaire de data.gouv en filtrant sur le département 974, puis transformé les
  colonnes `lat` et `long` en points GeoJSON (2 220 copropriétés, toutes géolocalisées).
- **Zones inondables** : Géorisques, cartographie de la Directive inondation, servie en **WFS** (un protocole
  standard pour télécharger des couches vecteur). Trois couches :
  - `ALEA_SYNT_01_02MOY_REU` : débordement de cours d'eau, scénario moyen (crue centennale) ;
  - `ALEA_SYNT_03_03MCC_CT_REU` : submersion marine, scénario moyen avec changement climatique ;
  - `LIMITETRI_REU` : le périmètre des territoires étudiés.

> **Dans QGIS, sans rien télécharger** : menu *Couche > Ajouter une couche > Ajouter une couche WFS*, bouton
> *Nouveau*, adresse `https://www.georisques.gouv.fr/services`, puis *Connexion* : la liste des couches apparaît,
> cherchez « REU ». C'est la méthode à connaître pour les données de l'État (DEAL, IGN, Géorisques).

**Attention, piège classique** : les zones inondables ne sont cartographiées que dans les territoires étudiés
(Saint-Denis, l'Ouest, le Sud...). Une copropriété hors de ces périmètres n'est pas « hors zone inondable », elle
est « hors zone étudiée ». C'est pour ça que la carte montre leur limite en pointillés.

## 2. Créer le projet et choisir le bon système de coordonnées

1. Ouvrez QGIS. *Projet > Nouveau*.
2. En bas à droite, cliquez sur le code du SCR (par défaut `EPSG:4326`). Tapez `2975` dans le filtre, choisissez
   **RGR92 / UTM zone 40S**, *OK*.
3. *Projet > Enregistrer sous* : `coproprietes-inondation-reunion.qgz`.

**Pourquoi d'abord ?** QGIS reprojette « à la volée » les couches pour les afficher ensemble, mais les calculs de
distance et de surface se font dans le SCR du projet ou de la couche. Le fixer dès le début évite les surprises.

## 3. Ajouter les couches

Glissez les cinq fichiers `.geojson` de `donnees/reunion/` dans la fenêtre de QGIS. Ils apparaissent dans le panneau
*Couches* à gauche. L'ordre compte : ce qui est en haut est dessiné par-dessus. Rangez-les ainsi, du haut vers le
bas : copropriétés, submersion, crue, territoires étudiés, communes.

Clic droit sur la couche des copropriétés > *Ouvrir la table d'attributs* : c'est votre table SQL. Chaque ligne est un
point ; les colonnes `lots`, `syndic_type`, `construction`, `commune` servent au style et à l'analyse.

## 4. Réparer, reprojeter et ranger dans un GeoPackage

Les données brutes ont deux défauts : elles sont en degrés (WGS84), et les zones inondables contiennent souvent des
polygones « invalides » (contours qui se croisent), qui font échouer les calculs.

1. **Réparer** : *Traitement > Boîte à outils*, cherchez **Réparer les géométries**, appliquez-le aux trois couches de
   zones.
2. **Regrouper** (facultatif mais plus propre) : **Regrouper** (*Dissolve*) sans champ : chaque couche de zone devient
   un seul polygone.
3. **Reprojeter** : clic droit sur une couche > *Exporter > Sauvegarder les entités sous...*
   - Format : **GeoPackage** ; Nom de fichier : `donnees/reunion/reunion.gpkg` ; Nom de la couche : `communes` (puis
     `coproprietes`, etc.) ;
   - SCR : **EPSG:2975**.
   Recommencez pour chaque couche, dans le même fichier `.gpkg`.
4. Retirez les couches GeoJSON du projet et ajoutez celles du GeoPackage.

**Pourquoi le GeoPackage ?** C'est une base SQLite : un seul fichier qui contient plusieurs couches, leurs index
spatiaux et leurs styles. C'est le format standard recommandé, bien meilleur que le vieux Shapefile (un nom de champ
limité à dix caractères, cinq fichiers par couche).

## 5. Le croisement : quelles copropriétés sont en zone inondable ?

1. *Vecteur > Outils de recherche > **Sélection par localisation***.
2. Sélectionner les entités depuis : **Copropriétés** ; où les entités **intersectent** ; en comparant aux entités
   de : **Zone inondable, crue centennale**. *Exécuter*. Les points concernés passent en jaune.
3. Relancez avec l'option *ajouter à la sélection courante* et la couche **submersion marine**.
4. En bas de la fenêtre, QGIS affiche le nombre d'entités sélectionnées. Ouvrez la table d'attributs et filtrez sur
   *Montrer les entités sélectionnées* : voilà votre liste.
5. Pour garder le résultat : clic droit sur la couche > *Exporter > Sauvegarder les entités sélectionnées sous...*
6. Pour l'avoir comme champ : ouvrez la **calculatrice de champ** (icône de boulier dans la table), nouveau champ
   entier `zone_inondable`, expression `is_selected()`. Cochez *Mettre à jour les entités sélectionnées seulement*
   décoché.

**L'équivalent SQL**, pour que le lien soit clair :

```sql
SELECT c.*
FROM coproprietes c
WHERE EXISTS (SELECT 1 FROM zones_inondables z WHERE ST_Intersects(c.geom, z.geom));
```

**Pour les statistiques** : *Vecteur > Outils d'analyse > **Statistiques basiques pour les champs*** sur la sélection
(somme des lots), ou **Compter les points dans les polygones** pour obtenir un total par commune.

## 6. Le style : faire parler la carte

Double-cliquez sur une couche pour ouvrir ses **Propriétés > Symbologie**.

**Communes** : *Symbole unique*, remplissage gris très clair, contour gris fin. C'est le fond : il doit se faire
oublier.

**Zones inondables** : remplissage bleu (crue) et bleu-vert (submersion), sans contour, opacité 60 %.

**Territoires étudiés** : remplissage transparent, contour en pointillés gris (*Style de trait > Tirets*).

**Copropriétés**, la couche principale :
1. Choisissez **Catégorisé**, valeur `syndic_type`, bouton *Classer*. Trois catégories : professionnel, bénévole,
   aucun connu.
2. Couleurs : gris pour « professionnel » (le cas normal), orange vif pour « aucun connu » (le point qui doit sauter
   aux yeux). Ces couleurs viennent d'une palette lisible par les daltoniens (Okabe-Ito).
3. **Taille selon les lots** : cliquez sur *Symbole*, puis sur le petit bouton à droite du champ *Taille*
   (« valeur définie par les données »), *Assistant*. Champ `lots`, méthode **Flannery** ou racine carrée, de 0,9 à
   4,2 mm. Pourquoi la racine ? L'œil compare des surfaces : un cercle de rayon double paraît quatre fois plus gros.
   Avec la racine carrée, la surface du cercle est proportionnelle au nombre de lots.
4. *Rendu de la couche > Contrôle de l'ordre de rendu* : trier par `lots` décroissant, pour que les grosses
   copropriétés soient dessous et ne cachent pas les petites.

## 7. La mise en page : de la carte à l'image du portfolio

*Projet > Nouvelle mise en page*, nommez-la « Carte portfolio ». Page A4 paysage (clic droit sur la page >
*Propriétés de la page*).

1. **Carte principale** : *Ajouter un élément > Ajouter une carte*, tracez un grand carré à gauche. Dans ses
   propriétés, *Définir l'emprise de la carte* sur la vue courante, ou réglez l'échelle.
2. **Encart** : une deuxième carte, plus petite, à droite, zoomée sur Saint-Denis. Dans les
   propriétés de la carte principale, rubrique *Aperçus*, ajoutez un aperçu lié à l'encart : un rectangle montre où
   il se trouve.
3. **Titre et sous-titre** : *Ajouter une étiquette*. Le titre dit le sujet, le sous-titre dit comment lire.
4. **Légende** : *Ajouter une légende*, décochez *Mise à jour automatique* et retirez la couche des communes, qui
   n'a pas besoin d'être expliquée.
5. **Barre d'échelle** (style *Boîte simple*, kilomètres) et **flèche du nord** (*Ajouter une image*, onglet des
   flèches).
6. **Le constat** en gras, puis les **sources** en petit : une carte sans source ne vaut rien.
7. *Mise en page > Exporter au format image* (200 dpi pour le web) et *Exporter au format PDF*.

## 8. Ce que vous pouvez dire en entretien

- « J'ai croisé le registre des copropriétés avec les zones inondables de la Directive inondation, en RGR92 / UTM
  40S, par une sélection par localisation. »
- « La limite des données : les zones ne sont cartographiées que dans les territoires étudiés, et un point
  représente l'adresse de la copropriété, pas l'emprise des bâtiments. »
- « Le même croisement s'écrit en SQL spatial avec `ST_Intersects` ; j'ai aussi automatisé la carte en PyQGIS. »

## 9. La Martinique : ce qui change

Tout le reste est identique ; seules quatre choses changent, et chacune est une bonne leçon.

1. **Le système de coordonnées.** La Martinique est dans un autre fuseau UTM et sur un autre référentiel :
   **RGAF09 / UTM zone 20N (EPSG:5490)**. Chaque territoire d'outre-mer a le sien (Guadeloupe : même EPSG:5490,
   Guyane : RGFG95 / UTM 22N, Mayotte : RGM04 / UTM 38S). Les données web en WGS84 sont les mêmes partout ; c'est la
   projection de travail qui change.
2. **Le nom des couches Géorisques** finit par `MTQ` au lieu de `REU`.
3. **La crue n'existe pas en couche « synthèse »** pour la Martinique. Elle est publiée en classes de hauteur d'eau
   (`ISO_HT_01_02MOY_MTQ` : de 0 à 50 cm, de 50 cm à 1 m, de 1 à 2 m, plus de 2 m). Pour obtenir la zone inondable, on
   fusionne toutes les classes avec **Regrouper**. Bonus : ces hauteurs permettent une carte plus fine, avec un dégradé
   de bleus du moins profond au plus profond (*Symbologie > Catégorisé* sur `ht_min`).
4. **Le service ne renvoie que 500 entités par requête.** La couche de crue en compte 1 972 : téléchargée d'un coup,
   elle aurait été tronquée sans aucun message d'erreur. Dans QGIS, la connexion WFS gère la pagination toute seule
   (*Options > Activer la pagination*). En script, on demande les pages une à une (`count=500&startIndex=0`, puis
   `500`, `1000`...). Un réflexe à garder : **si un résultat tombe pile sur un chiffre rond (500, 1 000, 10 000),
   c'est presque toujours une limite, pas la réalité.**

---

# Tutoriel raster : la pluie et le relief

La première carte n'utilisait que des **vecteurs** (points et polygones). Celles-ci utilisent des **rasters** : une
grille de pixels où chaque pixel porte une valeur (une altitude, une hauteur de pluie). C'est l'autre moitié du métier.

## 10. Le relief : assembler, reprojeter, découper

**Les données.** Le modèle numérique de terrain Copernicus GLO-30 (un pixel tous les 30 m, gratuit) est découpé en
dalles d'un degré sur un degré. Adresse d'une dalle :
`https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S21_00_E055_00_DEM/Copernicus_DSM_COG_10_S21_00_E055_00_DEM.tif`.
La Réunion est à cheval sur deux dalles (`S21_00_E055_00` et `S22_00_E055_00`), la Martinique aussi
(`N14_00_W061_00` et `N14_00_W062_00`). Pour de la France, l'IGN publie aussi le RGE ALTI, plus précis.

> **Erreur instructive** : la première version de la carte de la Martinique n'avait que la dalle `W061`, qui va de
> 61° à 60° Ouest. Toute la côte caraïbe, à l'ouest de 61°, était sans relief : une coupure verticale nette au milieu de
> l'île. Toujours vérifier l'emprise des données avant de chercher un bug ailleurs.

1. Glissez les dalles dans QGIS.
2. *Raster > Divers > **Fusionner*** : une seule couche pour l'île.
3. *Raster > Projections > **Projection (warp)*** : SCR cible `EPSG:2975`, ré-échantillonnage **bilinéaire**,
   résolution 30 m. Bilinéaire parce que l'altitude est une valeur continue ; pour un raster de catégories
   (occupation du sol), on prendrait le **plus proche voisin**, pour ne pas inventer de catégorie intermédiaire.
4. *Raster > Extraction > **Découper un raster selon une couche de masque*** : masque = les communes regroupées
   (*Regrouper*), cochez *Découper l'étendue à celle de la couche de masque*. La mer disparaît.
5. *Raster > Analyse > **Ombrage*** : azimut 315°, hauteur 45°, cochez *multidirectionnel*. On éclaire le relief comme
   un soleil venant du nord-ouest, l'éclairage auquel l'œil est habitué.

Dans le style de l'ombrage, mettez le **mode de fusion** sur *Multiplier* et l'opacité vers 45 % : l'ombrage assombrit
la couche du dessous sans la cacher. C'est le réglage qui fait la différence entre une carte plate et une carte qui a du
relief.

## 11. La pluie : de 105 points à une surface continue

**Préparer les stations.** Météo-France publie, par département, les relevés mensuels de chaque station
(`MENSQ_974_previous-1950-2024.csv.gz` sur data.gouv.fr). `preparer_climat_energie.py` calcule pour chaque station la
**pluie annuelle moyenne sur la normale 1991-2020**, en ne gardant que les années complètes (12 mois renseignés), et les
stations qui en ont au moins 10. Une année avec deux mois manquants ferait baisser la moyenne à tort.

**Interpoler.** *Traitement > Boîte à outils > **Interpolation IDW*** (inverse de la distance pondérée) :

- couche : les stations, attribut `pluie_mm` ;
- coefficient de distance (puissance) : 2 ;
- taille du pixel : 100 m, étendue : celle de l'île.

Le principe : la valeur d'un pixel est la moyenne des stations, pondérée par l'inverse du carré de leur distance. Plus
une station est proche, plus elle compte. Ensuite, on **découpe** le résultat avec le masque de l'île, comme le relief.

**Ses limites, à savoir dire en entretien** :

- les « œils de bœuf » : autour d'une station très différente de ses voisines, l'IDW dessine des cercles concentriques
  (visibles autour des hauts de Sainte-Rose) ;
- l'IDW ignore le relief entre les stations. À La Réunion, la pluie dépend d'abord de l'altitude et de l'exposition
  aux alizés. Une méthode plus juste serait une **régression sur l'altitude**, puis l'interpolation des résidus, ou un
  **krigeage** : c'est le chapitre suivant d'un cours de géostatistique.

**Les isohyètes** (lignes d'égale pluie) : *Raster > Extraction > **Courbes de niveau***, intervalle 1 000, nom du champ
`pluie_mm`. Étiquetez-les (*Étiquettes > Valeur unique*, placement *Courbé*, avec un tampon blanc pour la lisibilité).

**La couleur.** *Symbologie > **Pseudo-couleur à bande unique***, interpolation **Discrète**, et des classes saisies à la
main : 1 000, 1 500, 2 000, 3 000, 4 000, 6 000, 8 000 mm. Les mêmes classes pour les deux îles, sinon la Martinique,
étalée sur sa propre échelle, paraîtrait aussi arrosée que La Réunion. Palette bleue séquentielle : du clair au foncé,
lisible même imprimée en gris.

## 12. La carte de l'électricité

**Les données** viennent d'OpenStreetMap, par l'API Overpass (la requête est en tête de `preparer_climat_energie.py`) :
lignes et câbles à 63 000 V, postes sources, centrales avec leur source d'énergie et leur puissance. Dans QGIS, le
greffon **QuickOSM** fait la même requête sans code.

**Les styles à retenir :**

1. **Relief teinté** : *Pseudo-couleur*, interpolation **Linéaire** cette fois (l'altitude est continue), des verts
   pâles en bas aux bruns clairs en haut, puis l'ombrage en *Multiplier* par-dessus. Les teintes restent pâles pour
   que les symboles ressortent.
2. **Centrales catégorisées par filière**, taille définie par l'expression
   `scale_linear(sqrt("mw"), 0, sqrt(240), 1.4, 9)` : racine carrée pour que la **surface** soit proportionnelle
   à la puissance. Une centrale sans puissance connue reçoit une petite taille fixe (`if("mw" is null, 1.4, ...)`).
3. **Lignes par règles** (*Symbologie > Ensemble de règles*) : `"type" = 'aérienne'` en trait plein, `"type" =
   'souterraine'` en tirets. Les règles servent dès qu'un style dépend d'une condition, pas seulement d'une valeur.
4. **Le nettoyage des données d'OSM.** OpenStreetMap est fait par des contributeurs. Les noms de filière ne suivent pas
   toujours les conversions récentes (le Gol et Bois-Rouge y sont encore « charbon »), et des segments isolés sont
   étiquetés 63 kV. Les corrections sont faites dans le script, commentées, et dites sur la carte.

## Pour aller plus loin

- Remplacer les points par les **bâtiments** (BD TOPO de l'IGN) pour un croisement plus juste.
- Refaire la pluie par **régression sur l'altitude + résidus**, et comparer avec l'IDW station par station
  (validation croisée : retirer une station, l'estimer avec les autres, mesurer l'erreur).
- Refaire le croisement en **SQL spatial** dans DuckDB (`INSTALL spatial`), pour l'intégrer au pipeline de
  l'observatoire.
