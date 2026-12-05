#!/usr/bin/env python3
"""
comptes_premium.py — Activer ou retirer le compte Premium d'un membre du site.

Le paiement en ligne n'est pas encore branché : en attendant, le plan
Premium s'active à la main avec ce script (sur le serveur, après connexion SSH).

Usage :
    python scripts/comptes_premium.py voir EMAIL
    python scripts/comptes_premium.py activer EMAIL [--plan premium|famille]
    python scripts/comptes_premium.py retirer EMAIL
    python scripts/comptes_premium.py liste

Le membre voit le changement à son prochain chargement de page (le plan est
relu à chaque requête, pas gardé dans le jeton de connexion).

Base utilisée : DATABASE_URL du fichier .env (SQLite alim_dev.db sinon).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")  # avant l'import de la session : DATABASE_URL lue à l'import
except ImportError:
    pass

from backend.core.auth_deps import PREMIUM_PLANS  # noqa: E402
from backend.core.validators import normalize_email  # noqa: E402
from backend.db.models import User  # noqa: E402
from backend.db.repositories import UserRepository  # noqa: E402
from backend.db.session import DATABASE_URL, db_session  # noqa: E402


def _set(email: str, plan: str) -> int:
    email = normalize_email(email)
    with db_session() as db:
        user = UserRepository(db).update_plan(email, plan)
        if user is None:
            print(f"Aucun compte pour {email}.", file=sys.stderr)
            return 1
    print(f"{email} : plan {plan}")
    return 0


def cmd_voir(args) -> int:
    email = normalize_email(args.email)
    with db_session() as db:
        user = UserRepository(db).get_by_email(email)
        if user is None:
            print(f"Aucun compte pour {email}.", file=sys.stderr)
            return 1
        plan = user.plan or "free"
    print(f"{email} : plan {plan}" + (" (Premium)" if plan in PREMIUM_PLANS else ""))
    return 0


def cmd_activer(args) -> int:
    return _set(args.email, args.plan)


def cmd_retirer(args) -> int:
    return _set(args.email, "free")


def cmd_liste(_args) -> int:
    with db_session() as db:
        rows = (db.query(User.email, User.plan).filter(User.plan.in_(sorted(PREMIUM_PLANS)))
                .order_by(User.email).all())
    for email, plan in rows:
        print(f"{email}\t{plan}")
    print(f"{len(rows)} compte(s) Premium.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Comptes Premium du site (activation manuelle).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("voir", help="Afficher le plan d'un compte")
    p.add_argument("email")
    p.set_defaults(func=cmd_voir)
    p = sub.add_parser("activer", help="Passer un compte en Premium")
    p.add_argument("email")
    p.add_argument("--plan", choices=sorted(PREMIUM_PLANS), default="premium")
    p.set_defaults(func=cmd_activer)
    p = sub.add_parser("retirer", help="Repasser un compte en gratuit")
    p.add_argument("email")
    p.set_defaults(func=cmd_retirer)
    p = sub.add_parser("liste", help="Lister les comptes Premium")
    p.set_defaults(func=cmd_liste)
    args = parser.parse_args(argv)
    print(f"Base : {DATABASE_URL.split('@')[-1]}", file=sys.stderr)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
