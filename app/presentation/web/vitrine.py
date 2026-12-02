"""Les sites réalisés, montrés sur /sites dans un aperçu utilisable (iframe).

Un site n'apparaît dans une iframe que s'il l'autorise (en-têtes `X-Frame-Options` et CSP `frame-ancestors`).
Plutôt que de le supposer, on le vérifie : en tâche de fond, au plus une fois par heure. Tant qu'un site refuse,
la page montre sa capture d'écran et un lien ; dès qu'il autorise axelclaude.fr, l'aperçu devient utilisable,
sans redéployer le portfolio.
"""
import logging
import re
import threading
import time
import urllib.request
from dataclasses import dataclass

ORIGINE = "https://axelclaude.fr"
_DUREE = 3600        # secondes entre deux vérifications d'un même site
_DELAI = 8           # secondes d'attente maximale par site

log = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class Site:
    cle: str
    nom: str
    url: str
    domaine: str
    genre: str
    periode: str
    resume: str
    points: tuple[str, ...]
    pile: tuple[str, ...]


SITES = (
    Site("lte", "LoueTonEngin", "https://louetonengin.fr/fr", "louetonengin.fr", "Marketplace et logiciel de location", "depuis juillet 2026",
         "La plateforme de location de matériel BTP que j'ai fondée : les particuliers et les artisans trouvent une machine "
         "près de leur chantier, les loueurs gèrent tout leur parc au même endroit.",
         ("recherche par engin et code postal, réservation en ligne",
          "espace loueur : planning, facturation, rentabilité par machine",
          "un compte de démonstration à manipuler sans rien saisir",
          "base PostgreSQL de plus de 120 migrations, 918 tests automatiques"),
         ("Rust", "Next.js", "PostgreSQL", "Android")),
    Site("mge", "MonGrosEngin", "https://mongrosengin.fr/accueil", "mongrosengin.fr", "Site et logiciel de gestion", "depuis septembre 2026",
         "Le site et l'outil de gestion d'une activité de mini-pelle avec chauffeur : le client demande son devis en ligne, "
         "l'entreprise suit tout le reste au même endroit.",
         ("devis en ligne", "planning des chantiers", "facturation, finances et échéances"),
         ("Rust", "Next.js", "PostgreSQL")),
    Site("mts", "Maromme Tir Sportif", "https://maromme-tir.fr/", "maromme-tir.fr", "Site de club et carnet d'entraînement", "2026",
         "Le site du club de tir de Maromme, avec un carnet d'entraînement pour les licenciés.",
         ("séances et courbes de progression", "assiduité et compétitions", "suivi du stock de munitions"),
         ("PHP", "SQLite")),
    Site("cdt", "Comité départemental de tir 76", "https://cdtir76.fr/", "cdtir76.fr", "Site institutionnel", "2026",
         "Le site du comité départemental de tir de Seine-Maritime, dérivé de celui du club : clubs, actualités, événements.",
         ("annuaire des clubs du département", "actualités et calendrier", "pages gérées par le comité lui-même"),
         ("PHP", "SQLite")),
)


def iframe_autorisee(entetes: list[tuple[str, str]], origine: str = ORIGINE) -> bool:
    """Le navigateur affichera-t-il ce site dans une iframe posée sur `origine` ?

    Une CSP `frame-ancestors` l'emporte sur `X-Frame-Options` dans les navigateurs actuels ; s'il y en a plusieurs
    (plusieurs en-têtes CSP), chacune doit l'autoriser. Sans `frame-ancestors`, seul `X-Frame-Options` décide.
    """
    origine = origine.rstrip("/")
    regles = [m.group(1).split() for nom, valeur in entetes if nom.lower() == "content-security-policy"
              for m in [re.search(r"frame-ancestors([^;]*)", valeur, re.I)] if m]
    if regles:
        return all("*" in sources or any(s.rstrip("/").lower() == origine for s in sources) for sources in regles)
    xfo = [valeur.strip().upper() for nom, valeur in entetes if nom.lower() == "x-frame-options"]
    return not any(v in ("DENY", "SAMEORIGIN") for v in xfo)


def _verifier(site: Site) -> bool:
    req = urllib.request.Request(site.url, headers={"User-Agent": "axelclaude.fr (apercu des realisations)"})
    try:
        with urllib.request.urlopen(req, timeout=_DELAI) as rep:   # suit les redirections : on lit la page finale
            return iframe_autorisee(list(rep.headers.items()))
    except Exception as exc:  # réseau, certificat, 5xx… : on montre la capture, jamais une iframe cassée
        log.info("Aperçu de %s non vérifié (%s)", site.domaine, exc)
        return False


_etat: dict[str, tuple[bool, float]] = {}
_verrou = threading.Lock()
_en_cours = False


def _tout_verifier() -> None:
    global _en_cours
    try:
        for site in SITES:
            autorise = _verifier(site)
            with _verrou:
                _etat[site.cle] = (autorise, time.time())
    finally:
        _en_cours = False


def rafraichir() -> None:
    """Lance une vérification en tâche de fond si aucune n'est en cours ; ne bloque jamais l'appelant."""
    global _en_cours
    with _verrou:
        if _en_cours:
            return
        _en_cours = True
    threading.Thread(target=_tout_verifier, name="apercus", daemon=True).start()


def apercus() -> dict[str, bool]:
    """Quels sites peuvent s'afficher en direct, d'après la dernière vérification (False si pas encore vérifié)."""
    maintenant = time.time()
    with _verrou:
        etat = dict(_etat)
    if len(etat) < len(SITES) or any(maintenant - t > _DUREE for _, t in etat.values()):
        rafraichir()
    return {s.cle: etat.get(s.cle, (False, 0))[0] for s in SITES}
