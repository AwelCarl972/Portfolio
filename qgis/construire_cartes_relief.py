"""Deux cartes sur fond de relief, pour La Réunion ou la Martinique :

- « pluie » : la pluie annuelle moyenne (normale 1991-2020) interpolée entre les stations Météo-France (IDW),
  découpée sur l'île, avec les isohyètes et le relief en ombrage ;
- « electricite » : les centrales par filière (taille selon la puissance), les lignes et postes 63 kV, sur le relief
  teinté selon l'altitude.

Étapes raster, dans l'ordre du tutoriel : assembler les dalles de relief (Copernicus DEM 30 m), les reprojeter et les
découper sur l'île, calculer l'ombrage, interpoler la pluie, tracer les isohyètes, styliser, mettre en page.

    "C:\\Program Files\\QGIS 4.2.3\\bin\\python-qgis.bat" construire_cartes_relief.py reunion
    "C:\\Program Files\\QGIS 4.2.3\\bin\\python-qgis.bat" construire_cartes_relief.py martinique
"""
import json
import math
import os
import sys

from qgis.core import (
    QgsApplication, QgsProject, QgsVectorLayer, QgsRasterLayer, QgsCoordinateReferenceSystem, QgsVectorFileWriter,
    QgsCoordinateTransformContext, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsSingleSymbolRenderer,
    QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsProperty, QgsSymbolLayer, QgsFeatureRequest,
    QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer, QgsPrintLayout, QgsLayoutItemMap,
    QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemScaleBar, QgsLayoutItemPicture, QgsLayoutPoint,
    QgsLayoutSize, QgsUnitTypes, QgsLayoutExporter, QgsTextFormat, QgsPalLayerSettings, QgsVectorLayerSimpleLabeling,
    QgsTextBufferSettings, QgsRuleBasedRenderer, QgsMapLayerLegendUtils,
)
from qgis.core import Qgis
from qgis.PyQt.QtGui import QColor, QFont, QPainter

TERRITOIRES = {
    "reunion": {"nom": "La Réunion", "epsg": "EPSG:2975", "projection": "RGR92 / UTM 40S",
                "thermique": "Thermique (bioliquide)",
                "constat": "Les grosses centrales sont sur la côte : thermique au bioliquide au Port et à Saint-Pierre, "
                           "bagasse et bois au Gol et à Bois-Rouge. L'hydraulique ({hydraulique} MW) est à l'est, là où il "
                           "pleut le plus. {mw} MW recensés, {postes} postes sources 63 kV.",
                "dalles": ["Copernicus_DSM_COG_10_S21_00_E055_00_DEM.tif", "Copernicus_DSM_COG_10_S22_00_E055_00_DEM.tif"]},
    "martinique": {"nom": "la Martinique", "epsg": "EPSG:5490", "projection": "RGAF09 / UTM 20N",
                   "thermique": "Thermique (fioul)",
                   "constat": "Deux centrales au fioul, Bellefontaine et la Pointe des Carrières, portent {pct_thermique} % "
                              "de la puissance recensée ({thermique} MW sur {mw}). Aucune centrale hydraulique : l'île n'a "
                              "pas les rivières de La Réunion. {postes} postes sources 63 kV.",
                   "dalles": ["Copernicus_DSM_COG_10_N14_00_W061_00_DEM.tif", "Copernicus_DSM_COG_10_N14_00_W062_00_DEM.tif"]},
}
CLE = sys.argv[1] if len(sys.argv) > 1 else "reunion"
T = TERRITOIRES[CLE]
EN_ILE = "à La Réunion" if CLE == "reunion" else "en Martinique"

ICI = os.path.dirname(os.path.abspath(__file__))
DOSSIER = os.path.join(ICI, "donnees", CLE)
RELIEF_BRUT = os.path.join(ICI, "donnees", "relief")
GPKG = os.path.join(DOSSIER, f"{CLE}.gpkg")  # le GeoPackage de la première carte : on y ajoute nos couches
SORTIE = os.path.join(ICI, "export", CLE)
STATIQUE = os.path.join(ICI, "..", "app", "presentation", "web", "static", "sig")
COMPRESSION = "COMPRESS=DEFLATE|PREDICTOR=2|ZLEVEL=9"
os.makedirs(SORTIE, exist_ok=True)
os.makedirs(STATIQUE, exist_ok=True)

qgs = QgsApplication([], False)
qgs.initQgis()
sys.path.append(os.path.join(QgsApplication.prefixPath(), "python", "plugins"))
import processing  # noqa: E402
from processing.core.Processing import Processing  # noqa: E402
Processing.initialize()

SCR = QgsCoordinateReferenceSystem(T["epsg"])


def run(alg, **params):
    params.setdefault("OUTPUT", "memory:" if not alg.startswith("gdal:") else "TEMPORARY_OUTPUT")
    return processing.run(alg, params)["OUTPUT"]


def vers_gpkg(source, nom):
    """GeoJSON (WGS84) -> couche du GeoPackage, reprojetée."""
    lyr = QgsVectorLayer(os.path.join(DOSSIER, source), nom, "ogr")
    assert lyr.isValid(), source
    lyr = run("native:reprojectlayer", INPUT=lyr, TARGET_CRS=SCR)
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName, opts.layerName = "GPKG", nom
    opts.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
    err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, GPKG, QgsCoordinateTransformContext(), opts)
    assert err[0] == QgsVectorFileWriter.NoError, err


def couche(nom, titre):
    lyr = QgsVectorLayer(f"{GPKG}|layername={nom}", titre, "ogr")
    assert lyr.isValid(), nom
    return lyr


assert os.path.exists(GPKG), "lancer d'abord construire_carte.py pour cette île (communes)"
for source, nom in [("pluie_stations.geojson", "pluie_stations"), ("electricite_lignes.geojson", "electricite_lignes"),
                    ("electricite_postes.geojson", "electricite_postes"),
                    ("electricite_centrales.geojson", "electricite_centrales")]:
    vers_gpkg(source, nom)
communes = couche("communes", "Communes")
ile = run("native:dissolve", INPUT=communes, FIELD=[])  # le contour de l'île, pour découper les rasters

# 1. Relief : assembler, reprojeter à 30 m, découper sur l'île, ombrer ---------------------------------------------
RELIEF = os.path.join(DOSSIER, "relief.tif")
OMBRAGE = os.path.join(DOSSIER, "ombrage.tif")
dalles = [os.path.join(RELIEF_BRUT, d) for d in T["dalles"]]
assemble = run("gdal:merge", INPUT=dalles, DATA_TYPE=5) if len(dalles) > 1 else dalles[0]
reproj = run("gdal:warpreproject", INPUT=assemble, TARGET_CRS=SCR, RESAMPLING=1, TARGET_RESOLUTION=30, NODATA=-9999)
run("gdal:cliprasterbymasklayer", INPUT=reproj, MASK=ile, CROP_TO_CUTLINE=True, KEEP_RESOLUTION=True, NODATA=-9999,
    OPTIONS=COMPRESSION, DATA_TYPE=6, OUTPUT=RELIEF)
run("gdal:hillshade", INPUT=RELIEF, BAND=1, Z_FACTOR=1.0, AZIMUTH=315, ALTITUDE=45, MULTIDIRECTIONAL=True,
    OPTIONS=COMPRESSION, OUTPUT=OMBRAGE)

# 2. Pluie : interpolation IDW entre les stations, découpe, isohyètes -------------------------------------------------
PLUIE = os.path.join(DOSSIER, "pluie_idw.tif")
stations = couche("pluie_stations", "Stations Météo-France")
idx = stations.fields().indexOf("pluie_mm")
emprise = ile.extent()
emprise.grow(1000)
ext = f"{emprise.xMinimum()},{emprise.xMaximum()},{emprise.yMinimum()},{emprise.yMaximum()} [{T['epsg']}]"
brut = run("qgis:idwinterpolation", INTERPOLATION_DATA=f"{stations.source()}::~::0::~::{idx}::~::0",
           DISTANCE_COEFFICIENT=2.0, EXTENT=ext, PIXEL_SIZE=100, OUTPUT="TEMPORARY_OUTPUT")
run("gdal:cliprasterbymasklayer", INPUT=brut, MASK=ile, CROP_TO_CUTLINE=True, KEEP_RESOLUTION=True, NODATA=-9999,
    OPTIONS=COMPRESSION, OUTPUT=PLUIE)
iso = run("gdal:contour", INPUT=PLUIE, BAND=1, INTERVAL=1000, FIELD_NAME="pluie_mm", OUTPUT="TEMPORARY_OUTPUT")
iso = QgsVectorLayer(iso, "iso", "ogr")
opts = QgsVectorFileWriter.SaveVectorOptions()
opts.driverName, opts.layerName = "GPKG", "isohyetes"
opts.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
QgsVectorFileWriter.writeAsVectorFormatV3(run("native:reprojectlayer", INPUT=iso, TARGET_CRS=SCR), GPKG,
                                          QgsCoordinateTransformContext(), opts)

# Chiffres pour le texte de la carte.
vals = sorted((f["pluie_mm"], f["nom"], f["altitude"]) for f in stations.getFeatures())
centrales = couche("electricite_centrales", "Centrales")
par_filiere = {}
for f in centrales.getFeatures():
    par_filiere[f["filiere"]] = par_filiere.get(f["filiere"], 0) + (f["mw"] or 0)
chiffres = {"stations": len(vals), "plus_sec": vals[0], "plus_arrose": vals[-1],
            "mw_par_filiere": {k: round(v) for k, v in par_filiere.items()},
            "lignes": couche("electricite_lignes", "l").featureCount(), "postes": couche("electricite_postes", "p").featureCount()}
with open(os.path.join(SORTIE, "chiffres-relief.json"), "w", encoding="utf-8") as fh:
    json.dump(chiffres, fh, ensure_ascii=False, indent=2)
print(json.dumps(chiffres, ensure_ascii=False))


# 3. Styles ------------------------------------------------------------------------------------------------------
def pseudocouleur(lyr, paliers, discret=True):
    """paliers : [(valeur, (r, g, b), étiquette)] ; en discret, chaque valeur est la borne haute de la classe."""
    rampe = QgsColorRampShader()
    rampe.setColorRampType(QgsColorRampShader.Discrete if discret else QgsColorRampShader.Interpolated)
    rampe.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(*c), e) for v, c, e in paliers])
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(rampe)
    rendu = QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, shader)
    lyr.setRenderer(rendu)


def ombrage(titre, opacite):
    lyr = QgsRasterLayer(OMBRAGE, titre)
    lyr.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    lyr.renderer().setOpacity(opacite)
    return lyr


def contour_communes():
    lyr = couche("communes", "Communes")
    lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "255,255,255,170", "outline_width": "0.25"})))
    return lyr


def fond_ile(couleur="246,244,239"):
    lyr = couche("communes", "Île")
    lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": couleur, "outline_color": "120,120,120", "outline_width": "0.35"})))
    return lyr


# Mêmes classes pour les deux îles, pour pouvoir les comparer (palette bleue séquentielle, lisible en gris).
BLEUS = [(1000, (247, 251, 255), "moins de 1 000 mm"), (1500, (222, 235, 247), "1 000 à 1 500"),
         (2000, (198, 219, 239), "1 500 à 2 000"), (3000, (158, 202, 225), "2 000 à 3 000"),
         (4000, (107, 174, 214), "3 000 à 4 000"), (6000, (66, 146, 198), "4 000 à 6 000"),
         (8000, (33, 113, 181), "6 000 à 8 000"), (20000, (8, 69, 148), "plus de 8 000 mm")]
# Teintes d'altitude douces pour le fond de la carte électrique.
ALTITUDES = [(0, (232, 240, 222), "0 m"), (300, (220, 232, 200), "300"), (800, (232, 226, 196), "800"),
             (1500, (222, 206, 180), "1 500"), (2200, (206, 192, 178), "2 200"), (3100, (240, 238, 236), "3 070 m")]
FILIERES = [("thermique", T["thermique"], "80,80,80"), ("biomasse", "Biomasse (bagasse, bois)", "0,158,115"),
            ("hydraulique", "Hydraulique", "0,114,178"), ("eolien", "Éolien", "86,180,233"),
            ("solaire", "Solaire au sol", "230,159,0"), ("dechets", "Valorisation des déchets", "204,121,167")]


# 4. Mise en page commune ------------------------------------------------------------------------------------------
mm = QgsUnitTypes.LayoutMillimeters


def mise_en_page(projet, titre, sous_titre, couches_legende, constat, sources, fichier):
    layout = QgsPrintLayout(projet)
    layout.initializeDefaults()
    layout.setName(titre)
    page = layout.pageCollection().page(0)
    page.setPageSize("A4", page.Landscape if hasattr(page, "Landscape") else 1)

    def texte(contenu, x, y, w, h, taille_pt, gras=False, couleur=(30, 30, 30)):
        lab = QgsLayoutItemLabel(layout)
        lab.setText(contenu)
        fmt = QgsTextFormat()
        police = QFont("Segoe UI")
        police.setBold(gras)
        fmt.setFont(police)
        fmt.setSize(taille_pt)
        fmt.setColor(QColor(*couleur))
        lab.setTextFormat(fmt)
        lab.attemptMove(QgsLayoutPoint(x, y, mm))
        lab.attemptResize(QgsLayoutSize(w, h, mm))
        layout.addLayoutItem(lab)

    carte = QgsLayoutItemMap(layout)
    carte.attemptMove(QgsLayoutPoint(8, 28, mm))
    carte.attemptResize(QgsLayoutSize(190, 172, mm))
    carte.setCrs(SCR)
    e = ile.extent()
    e.grow(1500)
    carte.zoomToExtent(e)
    carte.setFrameEnabled(True)
    layout.addLayoutItem(carte)

    texte(titre, 8, 7, 280, 10, 18, gras=True)
    texte(sous_titre, 8, 17, 280, 7, 10, couleur=(90, 90, 90))

    legende = QgsLayoutItemLegend(layout)
    legende.setLinkedMap(carte)
    legende.setTitle("")
    legende.setSyncMode(Qgis.LegendSyncMode.Manual) if hasattr(Qgis, "LegendSyncMode") else legende.setAutoUpdateModel(False)
    racine = legende.model().rootGroup()
    racine.removeAllChildren()
    for lyr in couches_legende:
        noeud = racine.addLayer(lyr)
        if isinstance(lyr, QgsRasterLayer):
            # Le premier élément de légende d'un raster est le nom de la bande (« Band 1 (Gray) ») : on le masque.
            n = len(legende.model().layerLegendNodes(noeud))
            QgsMapLayerLegendUtils.setLegendNodeOrder(noeud, list(range(1, n)))
            legende.model().refreshLayerLegend(noeud)
    legende.attemptMove(QgsLayoutPoint(206, 28, mm))
    legende.setBackgroundEnabled(False)
    layout.addLayoutItem(legende)

    echelle = QgsLayoutItemScaleBar(layout)
    echelle.setStyle("Single Box")
    echelle.setLinkedMap(carte)
    echelle.applyDefaultSize()
    echelle.setUnits(QgsUnitTypes.DistanceKilometers)
    echelle.setUnitLabel("km")
    echelle.setNumberOfSegments(2)
    echelle.setNumberOfSegmentsLeft(0)
    echelle.setUnitsPerSegment(5)
    echelle.attemptMove(QgsLayoutPoint(12, 188, mm))
    layout.addLayoutItem(echelle)

    nord = QgsLayoutItemPicture(layout)
    nord.setPicturePath(os.path.join(QgsApplication.svgPaths()[0], "arrows", "NorthArrow_02.svg"))
    nord.attemptMove(QgsLayoutPoint(184, 32, mm))
    nord.attemptResize(QgsLayoutSize(10, 10, mm))
    layout.addLayoutItem(nord)

    texte(constat, 206, 140, 84, 40, 9, gras=True)
    texte(sources, 206, 178, 84, 30, 6.5, couleur=(110, 110, 110))
    layout.refresh()
    projet.layoutManager().addLayout(layout)

    exp = QgsLayoutExporter(layout)
    reglage = QgsLayoutExporter.ImageExportSettings()
    reglage.dpi = 200
    assert exp.exportToImage(os.path.join(SORTIE, f"{fichier}.png"), reglage) == QgsLayoutExporter.Success
    assert exp.exportToPdf(os.path.join(SORTIE, f"{fichier}.pdf"), QgsLayoutExporter.PdfExportSettings()) == QgsLayoutExporter.Success
    web = QgsLayoutExporter.ImageExportSettings()
    web.dpi = 130
    assert exp.exportToImage(os.path.join(STATIQUE, f"{CLE}-{fichier.split('-')[1]}.png"), web) == QgsLayoutExporter.Success


def nouveau_projet():
    projet = QgsProject.instance()
    projet.clear()
    projet.setCrs(SCR)
    return projet


def enregistrer(projet, nom, couches):
    for lyr in couches:
        projet.addMapLayer(lyr, False)
    racine = projet.layerTreeRoot()
    for lyr in couches:
        racine.addLayer(lyr)
    projet.writeEntry("Paths", "/Absolute", False)
    assert projet.write(os.path.join(ICI, f"{nom}-{CLE}.qgz"))


def nombre(v):
    return f"{v:,.0f}".replace(",", "\u202f")


# 5. Carte de la pluie ---------------------------------------------------------------------------------------------
projet = nouveau_projet()
pluie = QgsRasterLayer(PLUIE, "Pluie annuelle moyenne (1991-2020)")
pseudocouleur(pluie, BLEUS)
ombre = ombrage("Relief (ombrage)", 0.45)
isoh = couche("isohyetes", "Isohyètes (tous les 1 000 mm)")
isoh.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"line_color": "8,48,107,170", "line_width": "0.25"})))
etiq = QgsPalLayerSettings()
etiq.fieldName = 'format_number("pluie_mm", 0)'
etiq.isExpression = True
etiq.placement = QgsPalLayerSettings.Placement.Curved if hasattr(QgsPalLayerSettings, "Placement") else QgsPalLayerSettings.Curved
fmt = QgsTextFormat()
fmt.setFont(QFont("Segoe UI"))
fmt.setSize(6)
fmt.setColor(QColor(8, 48, 107))
tampon = QgsTextBufferSettings()
tampon.setEnabled(True)
tampon.setSize(0.6)
tampon.setColor(QColor(255, 255, 255, 200))
fmt.setBuffer(tampon)
etiq.setFormat(fmt)
isoh.setLabeling(QgsVectorLayerSimpleLabeling(etiq))
isoh.setLabelsEnabled(True)
stations.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
    {"name": "circle", "color": "255,255,255", "outline_color": "30,30,30", "outline_width": "0.2", "size": "1.1"})))
stations.setName("Stations Météo-France")
limites = contour_communes()
fond = fond_ile()
couches = [stations, isoh, limites, ombre, pluie, fond]
enregistrer(projet, "pluie", couches)
sec, arrose = chiffres["plus_sec"], chiffres["plus_arrose"]
mise_en_page(
    projet, f"La pluie {EN_ILE}",
    f"Pluie annuelle moyenne 1991-2020, interpolée entre {chiffres['stations']} stations Météo-France ; relief en ombrage",
    [pluie, isoh, stations],
    f"De {nombre(sec[0])} mm par an à {sec[1]} ({sec[2]} m) à {nombre(arrose[0])} mm à {arrose[1]} ({arrose[2]} m) : "
    f"il pleut {arrose[0] / sec[0]:.0f} fois plus d'un point de l'île à l'autre.",
    "Sources : Météo-France, données climatologiques mensuelles (data.gouv.fr), années complètes 1991-2020 ; relief : "
    "Copernicus DEM GLO-30 (© DLR e.V. 2010-2014 et © Airbus Defence and Space GmbH 2014-2018, fourni par l'Union "
    "européenne et l'ESA) ; communes : IGN via geo.api.gouv.fr. Interpolation par inverse de la distance (IDW, "
    f"puissance 2, pixel de 100 m) : elle ne tient pas compte du relief entre les stations. Projection {T['projection']}. "
    "Réalisation : Axel Claude, QGIS, décembre 2026.",
    "carte-pluie")

# 6. Carte de l'électricité ----------------------------------------------------------------------------------------
projet = nouveau_projet()
alti = QgsRasterLayer(RELIEF, "Altitude")
pseudocouleur(alti, ALTITUDES, discret=False)
ombre = ombrage("Relief (ombrage)", 0.55)
lignes = couche("electricite_lignes", "Lignes 63 kV")
regles = QgsRuleBasedRenderer(QgsLineSymbol.createSimple({"line_color": "30,30,30", "line_width": "0.5"}))
racine_r = regles.rootRule()
racine_r.removeChildAt(0)
for libelle, filtre, style in [("Ligne 63 kV aérienne", "\"type\" = 'aérienne'", {"line_color": "30,30,30", "line_width": "0.5"}),
                               ("Ligne 63 kV souterraine", "\"type\" = 'souterraine'",
                                {"line_color": "30,30,30", "line_width": "0.4", "line_style": "dash"})]:
    regle = QgsRuleBasedRenderer.Rule(QgsLineSymbol.createSimple(style), 0, 0, filtre, libelle)
    racine_r.appendChild(regle)
lignes.setRenderer(regles)
postes = couche("electricite_postes", "Postes sources 63 kV")
postes.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
    {"name": "square", "color": "255,255,255", "outline_color": "30,30,30", "outline_width": "0.35", "size": "1.8"})))
taille = QgsProperty.fromExpression('if("mw" is null, 1.4, scale_linear(sqrt("mw"), 0, sqrt(240), 1.4, 9))')
cats = []
presentes = set(par_filiere)
for valeur, libelle, rgb in FILIERES:
    if valeur not in presentes:
        continue
    sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": rgb, "outline_color": "255,255,255", "outline_width": "0.3"})
    sym.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.Size, taille)
    sym.setOpacity(0.92)
    cats.append(QgsRendererCategory(valeur, sym, f"{libelle} · {nombre(par_filiere[valeur])} MW"))
rendu = QgsCategorizedSymbolRenderer("filiere", cats)
rendu.setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause('coalesce("mw", 0)', False)]))
rendu.setOrderByEnabled(True)
centrales.setRenderer(rendu)
centrales.setName("Centrales (surface selon la puissance)")
limites = contour_communes()
couches = [centrales, postes, lignes, limites, ombre, alti]
enregistrer(projet, "electricite", couches)
total = sum(par_filiere.values())
constat_elec = T["constat"].format(mw=nombre(total), postes=chiffres["postes"],
                                   hydraulique=nombre(par_filiere.get("hydraulique", 0)),
                                   thermique=nombre(par_filiere.get("thermique", 0)),
                                   pct_thermique=round(100 * par_filiere.get("thermique", 0) / total))
mise_en_page(
    projet, f"Centrales électriques et réseau 63 kV {EN_ILE}",
    "Centrales par filière, surface du cercle proportionnelle à la puissance installée ; relief teinté selon l'altitude",
    [centrales, lignes, postes],
    constat_elec,
    "Sources : contributeurs OpenStreetMap (ODbL), extraits le 03/12/2026 : la puissance est celle déclarée dans OSM et "
    "les toitures solaires n'y figurent pas ; relief : Copernicus DEM GLO-30 (© DLR e.V. 2010-2014 et © Airbus Defence "
    "and Space GmbH 2014-2018, fourni par l'Union européenne et l'ESA) ; communes : IGN via geo.api.gouv.fr. "
    f"Projection {T['projection']}. Réalisation : Axel Claude, QGIS, décembre 2026.",
    "carte-electricite")
print("OK")
qgs.exitQgis()
