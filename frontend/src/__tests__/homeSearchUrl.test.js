import { describe, it, expect } from 'vitest';
import { queryFromHash, hashWithQuery } from '../homeSearchUrl';

describe('recherche de l\'accueil dans l\'adresse', () => {
  it('lit q dans le hash', () => {
    expect(queryFromHash('#/?q=lentilles')).toBe('lentilles');
    expect(queryFromHash('#/?q=pois%20chiches&x=1')).toBe('pois chiches');
    expect(queryFromHash('#/')).toBe('');
    expect(queryFromHash('')).toBe('');
  });

  it('écrit q en gardant le chemin et les autres paramètres', () => {
    expect(hashWithQuery('#/', 'lentilles')).toBe('#/?q=lentilles');
    expect(hashWithQuery('', 'pois chiches')).toBe('#/?q=pois+chiches');
    expect(hashWithQuery('#/?verifier=abc', 'soupe')).toBe('#/?verifier=abc&q=soupe');
    expect(hashWithQuery('#/?q=soupe', 'dahl')).toBe('#/?q=dahl');
  });

  it('retire q quand la recherche est vide', () => {
    expect(hashWithQuery('#/?q=soupe', '  ')).toBe('#/');
    expect(hashWithQuery('#/?q=soupe&verifier=abc', '')).toBe('#/?verifier=abc');
  });

  it('aller-retour', () => {
    expect(queryFromHash(hashWithQuery('#/', 'crème brûlée'))).toBe('crème brûlée');
  });
});
