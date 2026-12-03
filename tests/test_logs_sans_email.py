"""
tests/test_logs_sans_email.py — Les journaux de l'API ne contiennent pas d'adresse e-mail.

Les journaux de l'hébergeur sont gardés selon ses propres durées : une adresse
y est remplacée par un pseudonyme stable, qui suffit à suivre un compte.
"""
from __future__ import annotations

import io
import logging

from backend.core.logger import EmailMaskFilter, mask_emails, pseudonymize_email


def test_adresse_remplacee_par_un_pseudonyme_stable():
    a = mask_emails("Compte créé : Lea.Martin+test@exemple.fr (plan=free)")
    assert "@" not in a and "exemple.fr" not in a
    assert pseudonymize_email("lea.martin+test@exemple.fr") in a
    assert pseudonymize_email("LEA.martin+test@exemple.fr ") == pseudonymize_email("lea.martin+test@exemple.fr")
    assert mask_emails("rien à masquer") == "rien à masquer"


def test_filtre_sur_les_arguments_du_message():
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.addFilter(EmailMaskFilter())
    log = logging.getLogger("tests.logs_sans_email")
    log.addHandler(handler)
    log.propagate = False
    log.setLevel(logging.INFO)
    disabled = logging.root.manager.disable      # d'autres tests coupent les journaux
    logging.disable(logging.NOTSET)
    try:
        log.warning("Signalement par %s sur %s", "membre@exemple.com", "recette_1")
    finally:
        log.removeHandler(handler)
        logging.disable(disabled)
    out = buf.getvalue()
    assert "membre@exemple.com" not in out and "e-mail:" in out and "recette_1" in out


def test_installe_sur_les_journaux_de_l_api():
    import backend.core.logger  # noqa: F401  (installe le filtre au chargement)
    handlers = logging.getLogger().handlers
    assert any(isinstance(f, EmailMaskFilter) for h in handlers for f in h.filters)
