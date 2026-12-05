/**
 * Trois niveaux d'accès (2026-12-05) : sans compte, compte gratuit, Premium.
 * Le serveur applique les mêmes règles (tests/test_comptes_premium.py) ;
 * ici, on vérifie que le site invite au bon niveau et n'oublie aucune page.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { PAGE_ACCESS, canAccess, levelOf, pageAccess } from '../access';

describe('niveau du visiteur', () => {
  it('sans compte, compte gratuit, Premium', () => {
    expect(levelOf(null)).toBe('public');
    expect(levelOf({ email: 'a@b.fr', is_premium: false })).toBe('account');
    expect(levelOf({ email: 'a@b.fr' })).toBe('account');
    expect(levelOf({ email: 'a@b.fr', is_premium: true })).toBe('premium');
  });

  it('chaque niveau ouvre ceux du dessous, pas ceux du dessus', () => {
    expect(canAccess('public', 'public')).toBe(true);
    expect(canAccess('account', 'public')).toBe(false);
    expect(canAccess('premium', 'public')).toBe(false);
    expect(canAccess('account', 'account')).toBe(true);
    expect(canAccess('premium', 'account')).toBe(false);
    expect(canAccess('premium', 'premium')).toBe(true);
  });
});

describe('pages', () => {
  it('sans compte : accueil, recherche, fiches et pages légales seulement', () => {
    const open = Object.keys(PAGE_ACCESS).filter((p) => PAGE_ACCESS[p] === 'public').sort();
    expect(open).toEqual(['conditions', 'confidentialite', 'credits', 'faq', 'home',
      'ingredient', 'mentions-legales', 'premium', 'recipe']);
  });

  it('compte gratuit : profil, favoris, frigo et contributions', () => {
    for (const p of ['profil', 'favoris', 'frigo', 'contribute', 'my-recipes', 'notifications']) {
      expect(pageAccess(p)).toBe('account');
    }
  });

  it('Premium : le reste', () => {
    for (const p of ['planning', 'courses', 'nutrition', 'cycle', 'astro', 'cycle-astro', 'fodmap', 'sur-place']) {
      expect(pageAccess(p)).toBe('premium');
    }
  });

  it('chaque page du routeur a un niveau déclaré', () => {
    const src = readFileSync(fileURLToPath(new URL('../Router.jsx', import.meta.url)), 'utf-8');
    const pages = [...src.matchAll(/page:\s*'([^']+)'/g)].map((m) => m[1]);
    expect(pages.length).toBeGreaterThan(20);
    for (const p of pages) expect(PAGE_ACCESS, `page « ${p} »`).toHaveProperty([p]);
  });
});

describe('invitations', async () => {
  const { createElement } = await import('react');
  const { renderToStaticMarkup } = await import('react-dom/server');
  const { default: AccessGate } = await import('../components/AccessGate');
  const { default: PremiumPage } = await import('../pages/PremiumPage');
  const gate = (required, level) => renderToStaticMarkup(createElement(AccessGate, { required, level }));

  it('sans compte devant une page à compte : compte gratuit proposé', () => {
    const html = gate('account', 'public');
    expect(html).toContain('Créez votre compte gratuit');
    expect(html).toContain('Créer un compte ou se connecter');
  });

  it('sans compte devant une page Premium : compte d\'abord, Premium ensuite', () => {
    const html = gate('premium', 'public');
    expect(html).toContain('Fonction du compte Premium');
    expect(html).toContain('Créer un compte ou se connecter');
  });

  it('compte gratuit devant une page Premium : pas de bouton de connexion, paiement annoncé', () => {
    const html = gate('premium', 'account');
    expect(html).not.toContain('se connecter');
    expect(html).toContain('pas encore ouvert');
  });

  it('page Formules : trois colonnes, sans prix inventé', () => {
    const html = renderToStaticMarkup(createElement(PremiumPage, {}));
    for (const t of ['Sans compte', 'Compte gratuit', 'Premium', 'Bientôt']) expect(html).toContain(t);
    expect(html).not.toMatch(/€/);
  });
});
