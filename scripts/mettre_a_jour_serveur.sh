#!/usr/bin/env bash
# Mise à jour de l'API VEGALIM sur le serveur (alwaysdata), en SSH :
#     cd ~/vegalim && bash scripts/mettre_a_jour_serveur.sh
# puis redémarrer le site (alwaysdata > Web > Sites > Redémarrer).
#
# L'API réécrit en marche des fichiers suivis par git (prix acceptés, nutrition
# recalculée après une correction d'ingrédient) : un simple `git pull`
# refuserait de les écraser. La base garde ces décisions, donc on remet les
# fichiers à l'état du dépôt, on met à jour, et le redémarrage de l'API rejoue
# les décisions (backend/services/donnees_en_ligne.py). Le journal du site
# l'indique par une ligne « donnees_en_ligne.reappliquer ».
#
# Avant une mise à jour qui change la base (nouvelle migration) : lancer d'abord
# la tâche GitHub « Sauvegarde » à la main.
#
# Variables : PY (défaut venv/bin/python), BRANCHE (défaut master).
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PY:-venv/bin/python}"
BRANCHE="${BRANCHE:-master}"
# Même liste que FICHIERS_REECRITS dans backend/services/donnees_en_ligne.py
# (tests/test_donnees_en_ligne.py vérifie qu'elles concordent).
FICHIERS=(
  backend/data/config/prices_catalog.json
  backend/data/recipes/recipes.json
  backend/data/graphs/recipe_nutrition_graph_v1.json
  backend/data/graphs/recipe_scoring_graph_v1.json
  backend/data/ingredients/derived_from_base_recipes.json
)

# Mémoire limitée en SSH chez alwaysdata : avec les réglages par défaut, git
# fetch échouait (« fetch-pack: invalid index-pack output », 2026-12-04).
git -c pack.threads=1 -c pack.windowMemory=32m -c core.packedGitLimit=64m   fetch --quiet origin "$BRANCHE"
nouveaux=$(git rev-list --count "HEAD..origin/$BRANCHE")
if [ "$nouveaux" -eq 0 ]; then
  echo "Déjà à jour (rien de nouveau sur origin/$BRANCHE)."
  exit 0
fi
echo "$nouveaux nouveau(x) commit(s) :"
# Sans pager : une longue liste ouvrait « less » et bloquait le script.
git --no-pager log --oneline -n 40 "HEAD..origin/$BRANCHE"

# Autre fichier suivi modifié sur le serveur : on s'arrête plutôt que de l'écraser.
autres=$(git status --porcelain --untracked-files=no | cut -c4- | grep -vxF -f <(printf '%s\n' "${FICHIERS[@]}") || true)
if [ -n "$autres" ]; then
  echo "Fichiers modifiés sur le serveur, hors de ceux que l'API réécrit :" >&2
  printf '  %s\n' $autres >&2
  echo "Rien n'a été changé. Les examiner (git diff) avant de relancer." >&2
  exit 1
fi

git checkout -- "${FICHIERS[@]}"
git merge --ff-only "origin/$BRANCHE"
"$PY" -m pip install --quiet --disable-pip-version-check -r requirements.txt

echo
echo "Code à jour. Redémarrez maintenant le site : alwaysdata > Web > Sites > Redémarrer."
echo "Au démarrage, l'API applique les migrations puis rejoue prix et corrections acceptés."
