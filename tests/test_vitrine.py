"""Aperçus des sites réalisés : quand le navigateur acceptera-t-il d'afficher un site dans une iframe d'axelclaude.fr ?"""
from app.presentation.web.vitrine import SITES, iframe_autorisee


def test_sans_entete_le_site_s_affiche():
    assert iframe_autorisee([("Content-Type", "text/html")])


def test_x_frame_options_seul_bloque():
    assert not iframe_autorisee([("X-Frame-Options", "DENY")])
    assert not iframe_autorisee([("x-frame-options", "sameorigin")])


def test_frame_ancestors_qui_nomme_le_portfolio_l_emporte_sur_x_frame_options():
    assert iframe_autorisee([("X-Frame-Options", "SAMEORIGIN"),
                             ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'self' https://axelclaude.fr")])


def test_frame_ancestors_qui_ne_nomme_pas_le_portfolio_bloque():
    assert not iframe_autorisee([("Content-Security-Policy", "frame-ancestors 'none'")])
    assert not iframe_autorisee([("Content-Security-Policy", "frame-ancestors 'self' https://autre.fr")])


def test_chaque_csp_doit_autoriser():
    assert not iframe_autorisee([("Content-Security-Policy", "frame-ancestors https://axelclaude.fr"),
                                 ("Content-Security-Policy", "frame-ancestors 'none'")])


def test_chaque_site_a_ses_deux_captures():
    from pathlib import Path
    dossier = Path(__file__).parents[1] / "app/presentation/web/static/sites"
    for s in SITES:
        assert (dossier / f"{s.cle}-bureau.jpg").exists() and (dossier / f"{s.cle}-mobile.jpg").exists(), s.cle
