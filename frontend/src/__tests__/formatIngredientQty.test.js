import { describe, it, expect } from 'vitest';
import { formatIngredientQty, formatQty } from '../formatIngredientQty';

const PHYS = {
  garlic: { piece_g: 5, piece_label: 'gousse' },
  egg:    { piece_g: 60, piece_label: 'piece' },
};

describe('formatIngredientQty', () => {
  it('convertit en pièces quand le poids unitaire est connu', () => {
    expect(formatIngredientQty('garlic', 15, 'g', PHYS)).toBe('(3 gousses)');
    expect(formatIngredientQty('egg', 60, 'g', PHYS)).toBe('(1 pièce)');
  });

  it('résout les alias base/variante', () => {
    expect(formatIngredientQty('garlic/raw', 5, 'g', PHYS)).toBe('(1 gousse)');
  });

  it('propose une pincée pour les très petites quantités d’épices', () => {
    expect(formatIngredientQty('cumin', 1, 'g', PHYS)).toBe('(une pincée)');
  });

  it('convertit les liquides en cuillères', () => {
    expect(formatIngredientQty('soy_sauce', 15, 'ml', PHYS)).toBe('(1 c. à soupe)');
    expect(formatIngredientQty('soy_sauce', 5, 'ml', PHYS)).toBe('(1 c. à café)');
  });

  it('jamais de cuillère pour les herbes fraîches ni les légumes entiers', () => {
    expect(formatIngredientQty('basil', 15, 'g', PHYS)).toBe('');
    expect(formatIngredientQty('tomato', 15, 'g', PHYS)).toBe('');
  });

  it('renvoie une chaîne vide si une donnée manque', () => {
    expect(formatIngredientQty('', 10, 'g', PHYS)).toBe('');
    expect(formatIngredientQty('cumin', 0, 'g', PHYS)).toBe('');
    expect(formatIngredientQty('cumin', 10, null, PHYS)).toBe('');
  });
});

describe('formatQty', () => {
  it('virgule décimale sous 10, comme dans les étapes', () => {
    expect(formatQty(3.75)).toBe('3,8');
    expect(formatQty(2.5)).toBe('2,5');
  });
  it('pas de « ,0 » ni de décimale au-delà de 10', () => {
    expect(formatQty(3.96)).toBe('4');
    expect(formatQty(5)).toBe('5');
    expect(formatQty(312.5)).toBe('313');
  });
  it('équivalence en cuillères à la virgule', () => {
    expect(formatIngredientQty('soy_sauce', 22.5, 'ml', PHYS)).toBe('(1,5 c. à soupe)');
  });
});

describe('euros', () => {
  it('écrit les montants avec la virgule française', async () => {
    const { euros } = await import('../formatIngredientQty');
    expect(euros(3.4)).toBe('3,40');
    expect(euros(12)).toBe('12,00');
    expect(euros(undefined)).toBe('');
    expect(euros(null)).toBe('');
  });
});
