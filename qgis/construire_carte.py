"""Construit le projet QGIS « Copropriétés et zones inondables », pour La Réunion ou la Martinique.

Ce script refait en Python ce que le tutoriel (README.md) fait à la souris, dans le même ordre :
1. charger les couches brutes (GeoJSON en WGS84) ;
2. les reprojeter dans la projection officielle de l'île (RGR92 / UTM 40S pour La Réunion, RGAF09 / UTM 20N
   pour la Martinique), et les ranger dans un GeoPackage ;
3. croiser les copropriétés avec les zones inondables (sélection par localisation) ;
4. styliser les couches ;
5. composer la mise en page (carte de l'île, encart sur la ville principale, légende, échelle, sources) et
   l'exporter.

Lancement (QGIS installé) :
    "C:\\Program Files\\QGIS 4.2.3\\bin\\python-qgis.bat" construire_carte.py reunion
    "C:\\Program Files\\QGIS 4.2.3\\bin\\python-qgis.bat" construire_carte.py martinique
"""
import json
import os
import sys

from qgis.core import (
    QgsApplication, QgsProject, QgsVectorLayer, QgsCoordinateReferenceSystem, QgsVectorFileWriter,
    QgsCoordinateTransformContext, QgsFillSymbol, QgsMarkerSymbol, QgsCategorizedSymbolRenderer,
    QgsRendererCategory, QgsProperty, QgsSymbolLayer, QgsPrintLayout, QgsLayoutItemMap, QgsLayoutItemLabel,
    QgsLayoutItemLegend, QgsLayoutItemScaleBar, QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes, QgsRectangle,
    QgsLayoutExporter, QgsLegendStyle, QgsLayoutItemPicture, QgsLayoutItemMapOverview, QgsSingleSymbolRenderer,
    QgsLayerTreeLayer, QgsFeatureRequest, QgsExpression, QgsTextFormat,
)
from qgis.PyQt.QtGui import QColor, QFont

# Ce qui change d'une île à l'autre. Les noms de couches Géorisques finissent par le code du territoire ;
# pour la Martinique, la crue n'est publiée qu'en classes de hauteur d'eau (ISO_HT), dont l'union donne la zone.
TERRITOIRES = {
    "reunion": {
        "nom": "La Réunion", "epsg": "EPSG:2975", "projection": "RGR92 / UTM 40S",
        "crue": "ALEA_SYNT_01_02MOY_REU.geojson", "submersion": "ALEA_SYNT_03_03MCC_CT_REU.geojson",
        "tri": "LIMITETRI_REU.geojson",
        "encart": ("Saint-Denis", (55.415, -20.955, 55.565, -20.865)), "echelle_km": 5,
    },
    "martinique": {
        "nom": "la Martinique", "epsg": "EPSG:5490", "projection": "RGAF09 / UTM 20N",
        "crue": "ISO_HT_01_02MOY_MTQ.geojson", "submersion": "ALEA_SYNT_03_03MCC_MTQ.geojson",
        "tri": "LIMITETRI_MTQ.geojson",
        "encart": ("Fort-de-France et Le Lamentin", (-61.115, 14.575, -60.965, 14.665)), "echelle_km": 5,
    },
}
CLE = sys.argv[1] if len(sys.argv) > 1 else "reunion"
T = TERRITOIRES[CLE]

ICI = os.path.dirname(os.path.abspath(__file__))
BRUT = os.path.join(ICI, "donnees", CLE)
GPKG = os.path.join(BRUT, f"{CLE}.gpkg")
SORTIE = os.path.join(ICI, "export", CLE)
os.makedirs(SORTIE, exist_ok=True)

qgs = QgsApplication([], False)
qgs.initQgis()
sys.path.append(os.path.join(QgsApplication.prefixPath(), "python", "plugins"))
import processing  # noqa: E402
from processing.core.Processing import Processing  # noqa: E402
Processing.initialize()

projet = QgsProject.instance()
SCR = QgsCoordinateReferenceSystem(T["epsg"])
projet.setCrs(SCR)

# 1-2. Charger, reprojeter, écrire dans le GeoPackage ------------------------------------------------------
SOURCES = {
    "communes": "communes.geojson",
    "zones_inondables_crue": T["crue"],
    "zones_submersion": T["submersion"],
    "territoires_a_risque": T["tri"],
    "coproprietes": "coproprietes.geojson",
}
if os.path.exists(GPKG):
    os.remove(GPKG)
for nom, fichier in SOURCES.items():
    brut = QgsVectorLayer(os.path.join(BRUT, fichier), nom, "ogr")
    assert brut.isValid(), fichier
    # Les zones inondables arrivent en morceaux : on les répare puis on les fusionne en une seule géométrie.
    if nom.startswith("zones_") or nom == "territoires_a_risque":
        brut = processing.run("native:fixgeometries", {"INPUT": brut, "OUTPUT": "memory:"})["OUTPUT"]
        brut = processing.run("native:dissolve", {"INPUT": brut, "FIELD": [], "OUTPUT": "memory:"})["OUTPUT"]
    reproj = processing.run("native:reprojectlayer", {"INPUT": brut, "TARGET_CRS": SCR, "OUTPUT": "memory:"})["OUTPUT"]
    if nom != "coproprietes":
        # La reprojection peut recréer de petites invalidités : on répare encore, et on passe tout en
        # multipolygones (une commune peut avoir des îlots), comme l'exige le GeoPackage.
        reproj = processing.run("native:fixgeometries", {"INPUT": reproj, "OUTPUT": "memory:"})["OUTPUT"]
        reproj = processing.run("native:promotetomulti", {"INPUT": reproj, "OUTPUT": "memory:"})["OUTPUT"]
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = nom
    opts.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer if os.path.exists(GPKG)
                                 else QgsVectorFileWriter.CreateOrOverwriteFile)
    err = QgsVectorFileWriter.writeAsVectorFormatV3(reproj, GPKG, QgsCoordinateTransformContext(), opts)
    assert err[0] == QgsVectorFileWriter.NoError, err


def couche(nom, titre):
    lyr = QgsVectorLayer(f"{GPKG}|layername={nom}", titre, "ogr")
    assert lyr.isValid(), nom
    return lyr


communes = couche("communes", "Communes")
crue = couche("zones_inondables_crue", "Zone inondable, crue centennale")
submersion = couche("zones_submersion", "Zone de submersion marine")
tri = couche("territoires_a_risque", "Territoires à risque d'inondation étudiés")
copros = couche("coproprietes", "Copropriétés")

# 3. Croisement : quelles copropriétés sont en zone inondable ? -------------------------------------------
zones = processing.run("native:mergevectorlayers", {"LAYERS": [crue, submersion], "CRS": SCR,
                                                     "OUTPUT": "memory:"})["OUTPUT"]
zones = processing.run("native:fixgeometries", {"INPUT": zones, "OUTPUT": "memory:"})["OUTPUT"]
dans_tri = processing.run("native:extractbylocation", {"INPUT": copros, "PREDICATE": [0], "INTERSECT": tri,
                                                        "OUTPUT": "memory:"})["OUTPUT"]
inondables = processing.run("native:extractbylocation", {"INPUT": copros, "PREDICATE": [0], "INTERSECT": zones,
                                                          "OUTPUT": "memory:"})["OUTPUT"]


def stats(lyr):
    n = lots = 0
    par_syndic, par_commune = {}, {}
    for f in lyr.getFeatures():
        n += 1
        lots += f["lots"] or 0
        par_syndic[f["syndic_type"]] = par_syndic.get(f["syndic_type"], 0) + 1
        par_commune[f["commune"]] = par_commune.get(f["commune"], 0) + 1
    return {"coproprietes": n, "lots": lots, "par_syndic": par_syndic,
            "par_commune": dict(sorted(par_commune.items(), key=lambda kv: -kv[1]))}


chiffres = {"ile": stats(copros), "dans_territoires_etudies": stats(dans_tri), "en_zone_inondable": stats(inondables)}
with open(os.path.join(SORTIE, "chiffres.json"), "w", encoding="utf-8") as fh:
    json.dump(chiffres, fh, ensure_ascii=False, indent=2)
print(json.dumps(chiffres, ensure_ascii=False, indent=2))

# Le croisement devient aussi un champ de la couche, pour le style et pour l'utilisateur.
copros.startEditing()
from qgis.core import QgsField  # noqa: E402
from qgis.PyQt.QtCore import QMetaType  # noqa: E402
copros.addAttribute(QgsField("zone_inondable", QMetaType.Type.Int))
copros.updateFields()
idx = copros.fields().indexOf("zone_inondable")
ids_inond = {f["immatriculation"] for f in inondables.getFeatures()}
for f in copros.getFeatures():
    copros.changeAttributeValue(f.id(), idx, 1 if f["immatriculation"] in ids_inond else 0)
copros.commitChanges()

# 4. Styles ---------------------------------------------------------------------------------------------
communes.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "246,244,239", "outline_color": "160,160,160", "outline_width": "0.2"})))
tri.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "0,0,0,0", "outline_color": "90,90,90", "outline_width": "0.3", "outline_style": "dash"})))
crue.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "66,133,214,150", "outline_style": "no"})))
submersion.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "0,163,163,150", "outline_style": "no"})))

# Couleur selon le type de syndic, taille selon le nombre de lots (racine carrée : la surface du cercle
# est proportionnelle aux lots).
COULEURS = [("professionnel", "Syndic professionnel", "90,90,90"),
            ("bénévole", "Syndic bénévole", "230,159,0"),
            ("aucun connu", "Aucun syndic connu au registre", "213,94,0")]
taille = QgsProperty.fromExpression('scale_linear(sqrt(coalesce("lots", 1)), 1, sqrt(400), 0.8, 4.5)')
cats = []
for valeur, etiquette, rgb in COULEURS:
    sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": rgb, "outline_color": "255,255,255",
                                        "outline_width": "0.15", "size": "1.6"})
    # La taille se règle sur le symbole avant de créer la catégorie : rendu.categories() ne rend que des copies.
    sym.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.Size, taille)
    cats.append(QgsRendererCategory(valeur, sym, etiquette))
rendu = QgsCategorizedSymbolRenderer("syndic_type", cats)
copros.setRenderer(rendu)
# Les plus grosses dessous, les petites dessus.
rendu.setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause('"lots"', False)]))
rendu.setOrderByEnabled(True)

for lyr in (communes, tri, crue, submersion, copros):
    projet.addMapLayer(lyr, False)
racine = projet.layerTreeRoot()
for lyr in (copros, submersion, crue, tri, communes):
    racine.addLayer(lyr)

# 5. Mise en page A4 paysage ----------------------------------------------------------------------------
mm = QgsUnitTypes.LayoutMillimeters
layout = QgsPrintLayout(projet)
layout.initializeDefaults()
layout.setName("Carte portfolio")
page = layout.pageCollection().page(0)
page.setPageSize("A4", page.Landscape if hasattr(page, "Landscape") else 1)


def texte(contenu, x, y, w, h, taille_pt, gras=False, couleur="30,30,30"):
    lab = QgsLayoutItemLabel(layout)
    lab.setText(contenu)
    fmt = QgsTextFormat()
    police = QFont("Segoe UI")
    police.setBold(gras)
    fmt.setFont(police)
    fmt.setSize(taille_pt)
    fmt.setColor(QColor(*[int(c) for c in couleur.split(",")]))
    lab.setTextFormat(fmt)
    lab.attemptMove(QgsLayoutPoint(x, y, mm))
    lab.attemptResize(QgsLayoutSize(w, h, mm))
    layout.addLayoutItem(lab)
    return lab


ile = QgsLayoutItemMap(layout)
ile.attemptMove(QgsLayoutPoint(8, 28, mm))
ile.attemptResize(QgsLayoutSize(170, 170, mm))
ile.setCrs(SCR)
emprise = communes.extent()
emprise.grow(1500)
ile.zoomToExtent(emprise)
ile.setFrameEnabled(True)
layout.addLayoutItem(ile)

# Encart : la ville principale, où se concentrent les copropriétés.
encart = QgsLayoutItemMap(layout)
encart.attemptMove(QgsLayoutPoint(186, 28, mm))
encart.attemptResize(QgsLayoutSize(103, 78, mm))
encart.setCrs(SCR)
from qgis.core import QgsCoordinateTransform  # noqa: E402
vers_scr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), SCR, projet)
encart.zoomToExtent(vers_scr.transformBoundingBox(QgsRectangle(*T["encart"][1])))
encart.setFrameEnabled(True)
layout.addLayoutItem(encart)
apercu = QgsLayoutItemMapOverview("emprise encart", ile)
apercu.setLinkedMap(encart)
apercu.setFrameSymbol(QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "30,30,30",
                                                    "outline_width": "0.5"}))
ile.overviews().addOverview(apercu)

texte(f"Copropriétés et zones inondables à {T['nom']}".replace("à la M", "en M"), 8, 7, 280, 10, 18, gras=True)
nb_txt = f"{chiffres['ile']['coproprietes']:,}".replace(",", " ")
texte(f"{nb_txt} copropriétés immatriculées, colorées selon leur syndic ; taille proportionnelle au nombre de lots",
      8, 17, 280, 7, 10, couleur="90,90,90")
texte(f"Encart : {T['encart'][0]}", 186, 23, 103, 5, 8, couleur="90,90,90")

legende = QgsLayoutItemLegend(layout)
legende.setLinkedMap(ile)
legende.setTitle("")
legende.setAutoUpdateModel(False)
modele = legende.model().rootGroup()
modele.removeAllChildren()
for lyr in (copros, crue, submersion, tri):
    modele.addLayer(lyr)
legende.attemptMove(QgsLayoutPoint(186, 110, mm))
legende.setBackgroundEnabled(False)
layout.addLayoutItem(legende)

echelle = QgsLayoutItemScaleBar(layout)
echelle.setStyle("Single Box")
echelle.setLinkedMap(ile)
echelle.applyDefaultSize()
echelle.setUnits(QgsUnitTypes.DistanceKilometers)
echelle.setUnitLabel("km")
echelle.setNumberOfSegments(2)
echelle.setNumberOfSegmentsLeft(0)
echelle.setUnitsPerSegment(T["echelle_km"])
echelle.attemptMove(QgsLayoutPoint(12, 186, mm))
layout.addLayoutItem(echelle)

nord = QgsLayoutItemPicture(layout)
nord.setPicturePath(os.path.join(QgsApplication.svgPaths()[0], "arrows", "NorthArrow_02.svg"))
nord.attemptMove(QgsLayoutPoint(164, 32, mm))
nord.attemptResize(QgsLayoutSize(10, 10, mm))
layout.addLayoutItem(nord)

c = chiffres
inond = c["en_zone_inondable"]
part_sans = inond["par_syndic"].get("aucun connu", 0)
lots_txt = f"{inond['lots']:,}".replace(",", " ")
constat = (f"{inond['coproprietes']} copropriétés ({lots_txt} lots) ont leur adresse en zone inondable "
           f"(crue centennale ou submersion marine), dont {part_sans} sans syndic connu au registre.")
texte(constat, 186, 168, 103, 18, 9, gras=True)
texte("Sources : registre national d'immatriculation des copropriétés (3e trimestre 2025) ; Géorisques, Directive "
      "inondation, territoires à risque important d'inondation (scénario moyen) ; IGN-Admin Express via "
      "geo.api.gouv.fr. Les zones ne sont cartographiées que dans les territoires étudiés (pointillés). "
      f"Projection {T['projection']}. Réalisation : Axel Claude, QGIS, décembre 2026.",
      186, 186, 103, 20, 6.5, couleur="110,110,110")

layout.refresh()
projet.layoutManager().addLayout(layout)

exp = QgsLayoutExporter(layout)
png = QgsLayoutExporter.ImageExportSettings()
png.dpi = 200
assert exp.exportToImage(os.path.join(SORTIE, "carte-coproprietes-inondation.png"), png) == QgsLayoutExporter.Success
# Version légère pour le site (environ 1 500 pixels de large), copiée dans les fichiers statiques.
web = QgsLayoutExporter.ImageExportSettings()
web.dpi = 130
STATIQUE = os.path.join(ICI, "..", "app", "presentation", "web", "static", "sig")
os.makedirs(STATIQUE, exist_ok=True)
assert exp.exportToImage(os.path.join(STATIQUE, f"{CLE}.png"), web) == QgsLayoutExporter.Success
assert exp.exportToPdf(os.path.join(SORTIE, "carte-coproprietes-inondation.pdf"),
                       QgsLayoutExporter.PdfExportSettings()) == QgsLayoutExporter.Success

projet.writeEntry("Paths", "/Absolute", False)  # chemins relatifs : le projet s'ouvre sur un autre PC
assert projet.write(os.path.join(ICI, f"coproprietes-inondation-{CLE}.qgz"))
print("OK")
qgs.exitQgis()
