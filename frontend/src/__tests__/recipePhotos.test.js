import { describe, it, expect } from 'vitest';
import { listRecipePhotos } from '../../recipe-photos-plugin.js';
import { getRecipeImageUrl, recipePhotoUrl } from '../components/RecipeCard';

describe('photos de recettes', () => {
  const photos = listRecipePhotos();

  it('la liste lit le dossier public, sans les fichiers techniques', () => {
    expect(photos.length).toBeGreaterThan(500);
    expect(photos).toContain('ribollita-toscane');
    expect(photos.some(s => s.startsWith('_'))).toBe(false);
  });

  it('une recette avec photo donne son adresse', () => {
    expect(recipePhotoUrl('Ribollita Toscane')).toBe('/images/recipes/ribollita-toscane.jpg');
    expect(getRecipeImageUrl({ titles: { fr: 'Ribollita Toscane' } })).toBe('/images/recipes/ribollita-toscane.jpg');
    // résumés de l'API qui n'ont que title_fr
    expect(getRecipeImageUrl({ title_fr: 'Ribollita Toscane' })).toBe('/images/recipes/ribollita-toscane.jpg');
  });

  it('une recette sans photo ne produit pas de requête (null → illustration)', () => {
    expect(photos).not.toContain('garbure-gasconne');
    expect(recipePhotoUrl('Garbure Gasconne')).toBeNull();
    expect(getRecipeImageUrl({ titles: { fr: 'Garbure Gasconne' } })).toBeNull();
    expect(getRecipeImageUrl({})).toBeNull();
  });

  it('la photo envoyée par un membre reste prioritaire', () => {
    expect(getRecipeImageUrl({ image_url: '/contributions/photos/abc.jpg', titles: { fr: 'Garbure Gasconne' } }))
      .toMatch(/\/contributions\/photos\/abc\.jpg$/);
  });
});
