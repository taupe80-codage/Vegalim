/**
 * La page Crédits porte une obligation légale : les licences Creative Commons
 * imposent de citer l'auteur, la licence et la source. On vérifie donc qu'elle
 * rend sans erreur et qu'elle énonce bien ces obligations.
 *
 * Pas de JSX ici : la config vitest du projet ne charge pas le plugin React.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import CreditsPage from '../pages/CreditsPage';
import { licenseUrl } from '../photoLicense';

beforeEach(() => {
  // Le rendu statique n'exécute pas les effets, mais le composant ne doit pas
  // dépendre d'un fetch présent au moment de l'import.
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})));
});

describe('CreditsPage', () => {
  it('rend sans erreur avant le chargement des crédits', () => {
    const html = renderToStaticMarkup(createElement(CreditsPage));
    expect(html).toContain('Crédits photos');
    expect(html).toContain('Chargement des crédits');
  });

  it('énonce les obligations des licences Creative Commons', () => {
    const html = renderToStaticMarkup(createElement(CreditsPage));
    expect(html).toContain('Creative Commons');
    // React échappe l'apostrophe en &#x27; dans le rendu statique
    expect(html).toMatch(/citer l(&#x27;|')auteur/i);
    expect(html).toMatch(/indiquer la licence/i);
    expect(html).toMatch(/renvoyer vers la source/i);
  });

  it("cite les sources des données et la licence ODbL d'Open Food Facts", () => {
    const html = renderToStaticMarkup(createElement(CreditsPage));
    expect(html).toContain('Sources des données');
    expect(html).toContain('CIQUAL');
    expect(html).toContain('AGRIBALYSE');
    expect(html).toContain('Open Food Facts');
    expect(html).toContain('Open Database License');
  });
});

describe('licenseUrl', () => {
  it('relie chaque licence à son texte', () => {
    expect(licenseUrl('CC BY-SA 3.0 de')).toBe('https://creativecommons.org/licenses/by-sa/3.0/');
    expect(licenseUrl('CC0 1.0')).toBe('https://creativecommons.org/publicdomain/zero/1.0/');
    expect(licenseUrl('')).toBeNull();
  });
});
