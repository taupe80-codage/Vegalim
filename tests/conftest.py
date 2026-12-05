"""
conftest.py — Configuration globale pytest ALIM v6.

Marqueurs automatiques :
  - Les tests dans test_data_integrity.py qui dépendent de l'état du pipeline
    sont marqués @pipeline : ils peuvent échouer si build_indexes.py n'a pas
    été lancé (graphe de disponibilité désynchronisé).
"""
import pytest


def pytest_collection_modifyitems(items):
    """
    Applique automatiquement le marker 'pipeline' aux tests
    de cohérence données qui nécessitent le pipeline complet.
    """
    pipeline_tests = {
        "test_availability_couvre_tous_les_ingredients",
        "test_availability_valeurs_valides",
    }
    for item in items:
        if item.name in pipeline_tests:
            item.add_marker(
                pytest.mark.pipeline,
                append=False,
            )



@pytest.fixture(autouse=True)
def _premium_par_defaut(request):
    """
    Les tests des fonctions (planning, nutrition, versions…) ne portent pas sur
    le plan du compte : la dépendance Premium y laisse passer, avec l'utilisateur
    éventuellement connecté par le test (surcharge de get_optional_user) ou un
    membre fictif. Le verrou lui-même est testé dans test_comptes_premium.py,
    marqué « verrous », où cette surcharge est absente.
    """
    if request.node.get_closest_marker("verrous"):
        yield
        return
    from fastapi import Depends
    from backend.api.main import app
    from backend.core.auth_deps import get_optional_user, get_premium_user

    def _premium(user: dict | None = Depends(get_optional_user)) -> dict:
        return user or {"email": "premium@exemple.com"}

    app.dependency_overrides[get_premium_user] = _premium
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_premium_user, None)


def pytest_configure(config):
    """
    Les recettes publiées par les utilisateurs (community_recipes.json, généré
    à l'exécution et hors Git) ne doivent pas entrer dans les tests du
    catalogue : on pointe vers un fichier absent, avant la collecte (certains
    modules chargent les recettes à l'import). Les tests des contributions
    redirigent eux-mêmes ce chemin vers leur dossier temporaire.
    """
    import tempfile
    from pathlib import Path
    from backend.core import data_io
    data_io.COMMUNITY_RECIPES_PATH = Path(tempfile.mkdtemp(prefix="alim_communaute_")) / "community_recipes.json"
    data_io.load_recipes.cache_clear()
