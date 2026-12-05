/**
 * access.js — Ce que chaque visiteur peut ouvrir (décision du 2026-12-05).
 *
 *   'public'  : sans compte — accueil et recherche, fiches recettes et
 *               ingrédients, pages légales, FAQ, crédits ;
 *   'account' : compte gratuit — profil, favoris, Mon frigo, avis,
 *               propositions de recettes et de photos ;
 *   'premium' : compte Premium — tout le reste.
 *
 * Le serveur applique les mêmes règles (401 sans compte, 402 sans Premium) :
 * ce fichier ne sert qu'à afficher la bonne invitation au bon moment.
 */
import { useAuth } from './AuthContext';
import { navigate } from './Router';

export const PAGE_ACCESS = {
  home: 'public', recipe: 'public', ingredient: 'public', premium: 'public',
  faq: 'public', credits: 'public',
  'mentions-legales': 'public', confidentialite: 'public', conditions: 'public',

  profil: 'account', favoris: 'account', frigo: 'account',
  contribute: 'account', 'my-recipes': 'account',
  notifications: 'account', moderation: 'account',

  planning: 'premium', courses: 'premium', nutrition: 'premium',
  cycle: 'premium', astro: 'premium', 'cycle-astro': 'premium',
  fodmap: 'premium', 'sur-place': 'premium',
};

const RANK = { public: 0, account: 1, premium: 2 };

/** Niveau du visiteur : 'public' (sans compte), 'account' ou 'premium'. */
export function levelOf(user) {
  if (!user) return 'public';
  return user.is_premium ? 'premium' : 'account';
}

export function canAccess(required, level) {
  return RANK[level] >= RANK[required || 'public'];
}

/** Niveau requis par une page (les pages inconnues retombent sur l'accueil, public). */
export function pageAccess(page) {
  return PAGE_ACCESS[page] || 'public';
}

/**
 * Niveau du visiteur et garde pour un bouton :
 *   const { level, allow } = useAccess();
 *   onClick={() => allow('premium', onAuthClick) && ouvrir()}
 * Sans compte : ouvre la fenêtre de connexion ; compte gratuit devant une
 * fonction Premium : mène à la page Premium.
 */
export function useAccess() {
  const auth = useAuth();
  const level = levelOf(auth?.user);
  const allow = (required, onAuthClick) => {
    if (canAccess(required, level)) return true;
    if (level === 'public') onAuthClick?.();
    else navigate('/premium');
    return false;
  };
  return { level, loading: !!auth?.loading, allow };
}

/** Ce que chaque formule apporte (page Premium et invitations). */
export const OFFER = {
  public: [
    'Recherche dans tout le catalogue de recettes',
    'Fiches recettes complètes : ingrédients, étapes, nutrition, allergènes',
    'Fiches des ingrédients',
  ],
  account: [
    'Profil : régime, budget, ingrédients aimés ou évités',
    'Favoris gardés sur tous vos appareils',
    'Mon frigo : des recettes avec ce que vous avez',
    'Avis, propositions de recettes et de photos',
  ],
  premium: [
    'Planning de la semaine, budget fixe, batch cooking, anti-gaspillage',
    'Liste de courses',
    'Mode cuisine pas à pas, avec minuteurs et commandes vocales',
    'Nutrition : apports, carences, bilan de la semaine',
    'Cycle, astro et FODMAP',
    'Version vegan et versions modifiées des recettes',
    '« Sur place » et export du planning vers votre agenda',
  ],
};
