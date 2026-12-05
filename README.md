# ALIM v6 — Plateforme Culinaire Végétarienne

API de recommandation végétarienne et application web React.
1 062 recettes (dont 94 préparations de base), 96 cuisines, nutrition calculée
depuis CIQUAL / CNF / USDA. Auth JWT (B2C) + clé API (B2B).
PostgreSQL en production, SQLite en développement.

---

## Prérequis

- Python 3.13+ et Node.js 24+
- **Git LFS** : les 728 photos de recettes (`frontend/public/images/`) sont stockées
  avec Git LFS. Installer puis activer avant de cloner :

```bash
git lfs install
```

---

## Lancement rapide (développement)

```bash
pip install -r requirements-dev.txt
cp .env.example .env              # à la racine du projet
cd frontend && npm install && npm run build && cd ..
uvicorn backend.api.main:app --reload
```

- API et documentation : http://localhost:8000/docs
- Application : http://localhost:8000/ui
- Frontend en mode dev (rechargement à chaud) : `cd frontend && npm run dev`

Les migrations de base de données (Alembic) sont appliquées au démarrage.

---

## Variables d'environnement

Référence complète et commentée : [`.env.example`](.env.example).

| Variable | Rôle | Défaut |
|---|---|---|
| `APP_ENV` | `production` \| `development` | `development` (avertissement au démarrage) |
| `SECRET_KEY` | Clé JWT — **bloquante en production** | clé éphémère |
| `HEALTH_DATA_KEY` | Chiffrement Fernet des données de santé (RGPD Art. 9) — **bloquante en production** | données en clair |
| `ADMIN_EMAILS` | Emails autorisés sur `/admin/*` (en plus d'une clé API) et à la modération, une fois l'adresse confirmée | vide = admin désactivé |
| `TURNSTILE_SECRET_KEY` | Anti-robot Cloudflare Turnstile à l'inscription (clé publique : `VITE_TURNSTILE_SITE_KEY` au build du frontend) | vide = contrôle désactivé |
| `DATABASE_URL` | `postgresql://user:pwd@host:5432/db` | SQLite `alim_dev.db` |
| `CORS_ORIGINS` | Origines autorisées (virgules) | `*` |
| `REDIS_URL` | Rate limiting partagé entre workers | mémoire |
| `METRICS_TOKEN` | Jeton exigé pour `/metrics` en production | — |
| `JWT_EXPIRE_MINUTES` | Durée de validité des jetons | `1440` |
| `RESET_TOKEN_TTL_MINUTES` | Durée des jetons de réinitialisation | `30` |
| `LOG_LEVEL` / `LOG_FORMAT` | Niveau / `json` pour des logs structurés | `INFO` / texte |

Le jeton de réinitialisation de mot de passe n'est renvoyé dans la réponse
qu'avec `APP_ENV=development` **explicite** (jamais par défaut).

---

## Structure

```
├── backend/
│   ├── api/            ← main.py, router.py, routes/ (auth, recipes, nutrition,
│   │                     planning, profile, ingredients, frigo, graph, admin)
│   ├── core/           ← config, sécurité/JWT, rate limiting, data_io, data_cache
│   ├── db/             ← SQLAlchemy (models, session, repositories)
│   ├── engine/         ← moteurs : reco, score, search, rule (régimes, carbone…),
│   │                     planning (courses, budget), nutrition, cycle
│   ├── services/       ← couche service (reco, filtres, profils, clés API…)
│   └── data/           ← dataset JSON (recettes, ingrédients, nutrition, graphes, prix)
├── frontend/           ← React 19 + Vite, hash router maison, tests Vitest
├── alembic/            ← migrations de schéma
├── scripts/            ← pipeline nutrition, outils recettes, prix
├── tests/              ← pytest (données, routes, sécurité, migrations, moteurs…)
└── docs/               ← cahier des charges (CDC_*)
```

Les données chargées par l'API sont mises en cache et **rechargées
automatiquement** quand un fichier JSON de `backend/data/` change (pas de
redémarrage nécessaire après un rebuild).

---

## Routes principales

| Méthode | Route | Accès | Description |
|---|---|---|---|
| POST | `/auth/register`, `/auth/login` | public (limité) | Compte, jeton JWT ; anti-robot Turnstile si `TURNSTILE_SECRET_KEY` |
| POST | `/auth/verify-email`, `/auth/resend-verification` | public / JWT (limité) | Confirmation de l'adresse (lien de 48 h) |
| POST | `/auth/forgot-password`, `/auth/reset-password` | public (limité) | Réinitialisation (confirme aussi l'adresse) |
| DELETE | `/auth/account` | JWT | Suppression du compte (RGPD) |
| GET / POST | `/profil/`, `/profil/update` | JWT | Profil utilisateur |
| GET | `/recettes/top`, `/recettes/search`, `/recettes/{id}` | public | Catalogue |
| POST | `/recettes/recherche` | public, personnalisé si connecté | Recherche filtrée |
| POST | `/recettes/recommend` | JWT | Recommandation personnalisée |
| POST | `/nutrition/ajr_score` | public | Score AJR |
| GET | `/planning/mealplan` | public, personnalisé si connecté | Plan de repas |
| POST | `/planning/shopping_list_from_recipes` | public | Liste de courses chiffrée |
| PUT | `/planning/prices/{clé}` | JWT (limité) | Corriger un prix du catalogue |
| * | `/admin/*` | clé API + `ADMIN_EMAILS` | Pipeline, audits, rebuilds, purge des comptes inactifs, archive des fichiers pour la sauvegarde, contenu public pour le site statique |
| GET | `/healthz`, `/stats`, `/metrics` | public (`/metrics` protégé en prod) | Supervision |

Documentation interactive complète : `/docs` (désactivée en production).

---

## Clés API (B2B et administration)

```bash
python scripts/api_keys.py create email@exemple.com [--plan free|starter|pro] [--expires-days 90]
python scripts/api_keys.py list
python scripts/api_keys.py revoke <ID>            # ou --email email@exemple.com
python scripts/api_keys.py plan email@exemple.com pro
```

La clé n'est affichée qu'à la création (en-tête `X-API-Key`). Pour `/admin/*`,
l'email du compte doit aussi figurer dans `ADMIN_EMAILS`. En Docker :
`docker compose exec api python scripts/api_keys.py …`.

---

## Tests

```bash
pytest                              # backend
cd frontend && npm run lint && npm test && npm run build
```

Test de fumée d'une instance démarrée (compte jetable créé puis supprimé) :

```bash
python scripts/smoke_test.py --base-url https://mondomaine.com --metrics-token "$METRICS_TOKEN" --expect-production
```

La CI GitHub Actions (`.github/workflows/ci.yml`) lance, à chaque push sur
`master`, `main` ou `develop` : pytest, le lint, les tests et le build du
frontend, un job d'intégration (API en production avec 2 workers sur
PostgreSQL 16 et Redis 7, test de fumée, migrations et `alembic check`), puis
le build Docker.

---

## Rebuild des données

Les sources brutes (CIQUAL, CNF, USDA — 97 Mo) ne sont pas versionnées :
les placer dans `backend/data/nutrition/raw/` ; leurs empreintes attendues sont
dans `backend/data/nutrition/logs/raw_sources_manifest.json`.

```bash
python scripts/nutrition/build_n2_direct.py --promote
python scripts/nutrition/build_dict_v2.py
python scripts/nutrition/build_indexes.py
python scripts/recipes/fix_recipe_diet_allergens.py
python scripts/recipes/build_derived_base_registry.py   # alterner avec la ligne précédente jusqu'à 0 changement
python scripts/recipes/rebuild_graphs.py
python scripts/build_index.py                         # search_index.json
```

`run_pipeline.bat` (action « Rebuild complet » du launcher) enchaîne exactement
cette séquence puis les contrôles en lecture seule.

Portions irréalistes : `python scripts/recipes/propose_servings.py` (plats,
par l'énergie) ou `--components` (préparations de base, portions de référence
en grammes et rendement `yield_factor`) produit une proposition CSV à valider,
appliquée avec `--apply`.

`build_physical_v2.py` et `build_base_recipe_aliases.py` ne font **pas**
partie de ce rebuild : ils régénèrent
`ingredient_physical.json` et les alias de préparations avec d'autres clés que
les fichiers actuels (vérifié le 2026-09-14) — à ne relancer qu'après revue.

---

## Site statique (Cloudflare) + API (alwaysdata)

Montage retenu pour la mise en ligne (`recettes.sciencaroma.com`) : les pages pour
Google et l'appli sont des fichiers statiques sur Cloudflare, l'API seule tourne
ailleurs.

```bash
cd frontend && VITE_API_URL=https://<compte>.alwaysdata.net npm run build && cd ..
python scripts/build_static_site.py --out site-statique --api-origin https://<compte>.alwaysdata.net
```

Le dossier produit contient les 1 386 pages, l'appli sous `/ui`, le plan du site et
les fichiers `_headers` (en-têtes de sécurité, CSP avec l'origine de l'API) et
`_redirects` de Cloudflare. Le déploiement (`.github/workflows/deploy-site.yml`, après
chaque CI verte et chaque nuit) reprend d'abord le contenu publié en ligne
(`GET /admin/contenu-public` puis `scripts/contenu_en_ligne.py` : recettes et photos
des membres, corrections, prix modérés). Côté API : `CORS_ORIGINS=https://recettes.sciencaroma.com`,
un seul processus, `RATE_LIMIT_TRUSTED_HOPS` à mesurer (voir `.env.example`).

Sauvegarde quotidienne hors d'alwaysdata : `.github/workflows/sauvegarde.yml` appelle
`POST /admin/sauvegarde-chiffree`, qui fait sur le serveur le `pg_dump` de la base et
l'archive des fichiers que l'API écrit sur son disque (photos des membres…), les chiffre
avec GPG et les relit. GitHub ne reçoit que le fichier chiffré.

Mise à jour du serveur : `bash scripts/mettre_a_jour_serveur.sh` puis redémarrage,
jamais un simple `git pull`. L'API réécrit en marche des fichiers suivis par git
(prix, nutrition recalculée), et elle rejoue au démarrage les décisions de la
modération gardées en base (`backend/services/donnees_en_ligne.py`).
Guide complet, sauvegarde, restauration et mise à jour : `docs/MISE_EN_LIGNE.md`.

## Production (Docker)

```bash
cp .env.example .env    # APP_ENV=production, SECRET_KEY, HEALTH_DATA_KEY, POSTGRES_PASSWORD, CORS_ORIGINS…
docker compose up --build
```

Services : `api` (FastAPI + frontend compilé), `db` (PostgreSQL 16),
`redis`, `caddy` (HTTPS), `backup` (sauvegardes PostgreSQL).
