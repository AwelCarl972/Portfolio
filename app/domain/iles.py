"""La Martinique et La Réunion côte à côte : zones, règles de l'immobilier, implantation des entreprises (pur, sans I/O)."""
from .territory import MICRO_REGIONS, REGIONS

# Les deux îles : nom affiché et code de département. Ordre = ordre d'affichage.
ILES: list[tuple[str, str]] = [("Martinique", "972"), ("La Réunion", "974")]

# Martinique : les trois communautés d'agglomération, par code INSEE de commune
INTERCOS: list[tuple[str, str, tuple[str, ...]]] = [
    ("centre", "Centre (CACEM)", ("97209", "97213", "97224", "97229")),
    ("sud", "Sud (Espace Sud)", ("97202", "97206", "97207", "97210", "97217", "97220", "97221", "97223", "97226",
                                 "97227", "97231", "97232")),
    ("nord", "Nord (Cap Nord)", ("97201", "97203", "97204", "97205", "97208", "97211", "97212", "97214", "97215",
                                 "97216", "97218", "97219", "97222", "97225", "97228", "97230", "97233", "97234")),
]

# Une zone par commune : agglomération en Martinique, micro-région à La Réunion (celles de l'observatoire)
ZONES: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "Martinique": [(lib, codes) for _, lib, codes in INTERCOS],
    "La Réunion": [(r, tuple(c for c, z in MICRO_REGIONS.items() if z == r)) for r in REGIONS],
}

# Une vente retenue pour le prix au m² : un seul logement (maison ou appartement), sans local commercial,
# surface et prix au m² dans des bornes plausibles. Mêmes bornes que l'observatoire de La Réunion.
SURFACE_MIN, SURFACE_MAX = 15, 400
PRIX_M2_MIN, PRIX_M2_MAX = 500, 12_000

# En Martinique, une collectivité unique (CTM) remplace depuis 2015 la Région et le Département
LIBELLES_ACHETEUR = {"Martinique": {"Région et Département": "Collectivité territoriale (CTM)"}}

# Taille des appartements : nombre de pièces principales, 5 et plus regroupés
PIECES: list[tuple[int, str]] = [(1, "T1"), (2, "T2"), (3, "T3"), (4, "T4"), (5, "T5 et plus")]


def ile(code_insee: str | None) -> str | None:
    return next((nom for nom, dep in ILES if (code_insee or "").startswith(dep)), None)


def zone(code_insee: str | None) -> str | None:
    return next((lib for z in ZONES.values() for lib, codes in z if code_insee in codes), None)


def interco(code_insee: str | None) -> str | None:
    return next((lib for _, lib, codes in INTERCOS if code_insee in codes), None)


def vente_retenue(nb_logements: int, nb_locaux: int, surface: float | None, prix: float | None,
                  pieces: int | None = 1, nb_communes: int = 1) -> bool:
    """Même règle que la carte des prix (dvf_carte.py) : un seul logement, dans une seule commune, sans local commercial."""
    if nb_logements != 1 or nb_communes != 1 or nb_locaux or not surface or not prix or not pieces or pieces < 1:
        return False
    return SURFACE_MIN <= surface <= SURFACE_MAX and PRIX_M2_MIN <= prix / surface <= PRIX_M2_MAX


def pieces(n: int | None) -> str | None:
    if not n or n < 1:
        return None
    return PIECES[min(n, 5) - 1][1]


def implantation(code_postal: str | None, nom_ile: str = "Martinique") -> str:
    """Où est l'établissement qui a signé le marché : sur l'île de l'acheteur, ou ailleurs."""
    if not code_postal:
        return "Inconnue"
    dep = dict(ILES)[nom_ile]
    return "Sur l'île" if code_postal.startswith(dep) else "Hors de l'île"

# Carte des loyers (ANIL) : les quatre biens de référence, code du fichier, libellé et surface en m²
LOYER_SEGMENTS = [("app", "Appartement", 52), ("app12", "T1-T2", 37), ("app3", "T3 et plus", 72), ("mai", "Maison", 92)]
