"""emails en minuscules : une adresse = un seul compte, quelle que soit la casse

Revision ID: a8b9c0d1e2f3
Revises: c5d6e7f8a9b1
Create Date: 2026-11-27 18:00:00.000000

Jusqu'ici « Admin@x.fr » et « admin@x.fr » ouvraient deux comptes distincts
(clé primaire users.email sensible à la casse), et le second obtenait les
droits de modération, ADMIN_EMAILS étant comparé en minuscules. Le code
normalise désormais toute adresse entrante (core/validators.normalize_email) ;
cette migration met les adresses déjà enregistrées dans la même forme.

- Compte dont l'adresse n'est pas en minuscules : une ligne users est créée
  sous la forme normalisée, toutes les colonnes qui référencent users.email y
  sont rattachées, puis l'ancienne ligne est supprimée (la clé primaire ne
  peut pas être modifiée sur place tant que des lignes la référencent).
- Autres colonnes d'adresse (moderator_email, password_reset_tokens.email,
  api_users.email) : mises en minuscules sur place.
- Deux comptes qui ne diffèrent que par la casse : la migration s'arrête et
  les nomme. Il faut décider à la main lequel garder (rien n'est fusionné
  automatiquement : ce seraient les données de deux personnes différentes).

Sans effet sur une base vierge ou déjà normalisée. Pas de retour arrière :
la casse d'origine n'est pas conservée.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a8b9c0d1e2f3'
down_revision: Union[str, Sequence[str], None] = 'c5d6e7f8a9b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _norm(email: str) -> str:
    return email.strip().lower()


def _doublons(valeurs) -> dict[str, list[str]]:
    groupes: dict[str, list[str]] = {}
    for v in valeurs:
        if v is not None:
            groupes.setdefault(_norm(v), []).append(v)
    return {k: sorted(v) for k, v in groupes.items() if len(v) > 1}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    q = bind.dialect.identifier_preparer.quote
    tables = set(insp.get_table_names())
    if "users" not in tables:
        return

    # Colonnes qui référencent users.email (clés étrangères)
    refs: list[tuple[str, str]] = []
    for t in sorted(tables):
        for fk in insp.get_foreign_keys(t):
            if fk.get("referred_table") == "users" and fk.get("referred_columns") == ["email"]:
                refs.extend((t, c) for c in fk["constrained_columns"])

    emails = list(bind.execute(sa.text("SELECT email FROM users")).scalars())
    conflits = _doublons(emails)
    if conflits:
        detail = "; ".join(" / ".join(v) for v in conflits.values())
        raise RuntimeError(
            "Comptes qui ne diffèrent que par la casse de l'adresse : " + detail
            + ". Supprimer ou renommer l'un des deux avant de relancer la migration.")

    autres = [c["name"] for c in insp.get_columns("users") if c["name"] != "email"]
    liste = ", ".join(q(c) for c in autres)
    for ancien in emails:
        nouveau = _norm(ancien)
        if nouveau == ancien:
            continue
        bind.execute(sa.text(
            f"INSERT INTO users (email{', ' + liste if liste else ''}) "
            f"SELECT :nouveau{', ' + liste if liste else ''} FROM users WHERE email = :ancien"),
            {"nouveau": nouveau, "ancien": ancien})
        for t, c in refs:
            bind.execute(sa.text(f"UPDATE {q(t)} SET {q(c)} = :nouveau WHERE {q(c)} = :ancien"),
                         {"nouveau": nouveau, "ancien": ancien})
        bind.execute(sa.text("DELETE FROM users WHERE email = :ancien"), {"ancien": ancien})

    # Colonnes d'adresse sans clé étrangère
    deja = set(refs) | {("users", "email")}
    for t in sorted(tables):
        for col in insp.get_columns(t):
            c = col["name"]
            if (t, c) in deja or not (c == "email" or c.endswith("_email")):
                continue
            if t == "api_users":
                valeurs = bind.execute(sa.text(f"SELECT {q(c)} FROM {q(t)}")).scalars()
                conflits = _doublons(valeurs)
                if conflits:
                    detail = "; ".join(" / ".join(v) for v in conflits.values())
                    raise RuntimeError(f"Comptes API en double selon la casse : {detail}.")
            bind.execute(sa.text(
                f"UPDATE {q(t)} SET {q(c)} = LOWER(TRIM({q(c)})) "
                f"WHERE {q(c)} IS NOT NULL AND {q(c)} <> LOWER(TRIM({q(c)}))"))


def downgrade() -> None:
    # La casse d'origine des adresses n'est pas conservée : rien à restaurer.
    pass
