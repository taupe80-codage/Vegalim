// Liste des photos de recettes présentes dans public/images/recipes, figée au
// build dans le module virtuel « virtual:recipe-photos ».
//
// Sans elle, le site devinait /images/recipes/<slug>.jpg pour chaque recette :
// toutes celles qui n'ont pas de photo produisaient une requête en 404 (5 à 10
// par page) avant que l'illustration de repli ne s'affiche.
import { readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ID = 'virtual:recipe-photos'
const RESOLVED = '\0' + ID
const DIR = join(dirname(fileURLToPath(import.meta.url)), 'public', 'images', 'recipes')

export function listRecipePhotos(dir = DIR) {
  try {
    return readdirSync(dir)
      .filter(f => f.endsWith('.jpg') && !f.startsWith('_'))
      .map(f => f.slice(0, -4))
      .sort()
  } catch {
    return []   // dossier absent : aucune photo, le repli illustré partout
  }
}

export default function recipePhotos() {
  return {
    name: 'recipe-photos',
    resolveId(id) { return id === ID ? RESOLVED : null },
    load(id) {
      if (id !== RESOLVED) return null
      this.addWatchFile?.(DIR)
      return `export default new Set(${JSON.stringify(listRecipePhotos())});`
    },
  }
}
