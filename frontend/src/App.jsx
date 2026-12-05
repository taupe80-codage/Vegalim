/**
 * App.jsx — Orchestrateur VEGALIM
 *
 * Responsabilités :
 *  - Fournir RouterProvider + AuthProvider
 *  - Dispatcher les pages selon la route
 *  - Gérer l'état global du modal auth
 */

import { useEffect, useRef, useState } from 'react';
import { RouterProvider, useRouter } from './Router';
import { AuthProvider, useAuth } from './AuthContext';
import { ThemeProvider }    from './ThemeContext';
import { ToastProvider, useToast } from './ToastContext';
import { auth as authApi } from './api';
import { FavoritesProvider } from './FavoritesContext';
import Navbar            from './components/Navbar';
import AuthModal         from './components/AuthModal';
import VerifyEmailBanner from './components/VerifyEmailBanner';
import TermsBanner from './components/TermsBanner';
import HomePage          from './pages/HomePage';
import RecipeDetailPage  from './pages/RecipeDetailPage';
import IngredientPage    from './pages/IngredientPage';
import FrigoPage         from './pages/FrigoPage';
import PlanningPage      from './pages/PlanningPage';
import NutritionPage     from './pages/NutritionPage';
import ProfilePage       from './pages/ProfilePage';
import CyclePage         from './pages/CyclePage';
import AstroPage         from './pages/AstroPage';
import FavoritesPage     from './pages/FavoritesPage';
import ShoppingListPage  from './pages/ShoppingListPage';
import FodmapPage        from './pages/FodmapPage';
import FAQPage           from './pages/FAQPage';
import CreditsPage       from './pages/CreditsPage';
import { ConditionsPage, ConfidentialitePage, MentionsLegalesPage } from './pages/LegalPages';
import ContributePage    from './pages/ContributePage';
import MyRecipesPage     from './pages/MyRecipesPage';
import ModerationPage    from './pages/ModerationPage';
import NotificationsPage from './pages/NotificationsPage';
import SurPlacePage from './pages/SurPlacePage';
import PremiumPage from './pages/PremiumPage';
import AccessGate from './components/AccessGate';
import { canAccess, levelOf, pageAccess } from './access';
import { Link }          from './Router';
import './index.css';

// ── Dispatcher ────────────────────────────────────────────────────────────────

function PageDispatcher({ onAuthClick }) {
  const { page } = useRouter();
  const { user, loading } = useAuth();

  // Sans compte : accueil, recherche et fiches ; compte gratuit : profil,
  // favoris, frigo, contributions ; le reste est Premium (access.js).
  const required = pageAccess(page);
  if (required !== 'public') {
    if (loading) return null;                 // jeton en cours de vérification
    const level = levelOf(user);
    if (!canAccess(required, level)) {
      return <AccessGate required={required} level={level} onAuthClick={onAuthClick} />;
    }
  }

  switch (page) {
    case 'home':      return <HomePage />;
    case 'recipe':    return <RecipeDetailPage onAuthClick={onAuthClick} />;
    case 'ingredient': return <IngredientPage onAuthClick={onAuthClick} />;
    case 'frigo':     return <FrigoPage />;
    case 'sur-place': return <SurPlacePage />;
    case 'planning':  return <PlanningPage />;
    case 'nutrition': return <NutritionPage />;
    case 'profil':    return <ProfilePage onAuthClick={onAuthClick} />;
    case 'favoris':    return <FavoritesPage />;
    case 'cycle':      return <CyclePage />;
    case 'astro':      return <AstroPage />;
    case 'cycle-astro': return <CyclePage />;
    case 'courses':     return <ShoppingListPage />;
    case 'fodmap':      return <FodmapPage />;
    case 'faq':         return <FAQPage />;
    case 'credits':     return <CreditsPage />;
    case 'mentions-legales': return <MentionsLegalesPage />;
    case 'confidentialite':  return <ConfidentialitePage />;
    case 'conditions':       return <ConditionsPage />;
    case 'contribute':  return <ContributePage onAuthClick={onAuthClick} />;
    case 'my-recipes':  return <MyRecipesPage onAuthClick={onAuthClick} />;
    case 'moderation':  return <ModerationPage onAuthClick={onAuthClick} />;
    case 'notifications': return <NotificationsPage onAuthClick={onAuthClick} />;
    case 'premium':     return <PremiumPage onAuthClick={onAuthClick} />;
    default:          return <HomePage />;
  }
}

// ── App racine ────────────────────────────────────────────────────────────────

function AppInner() {
  // Lien de réinitialisation reçu par e-mail : #/?reinitialiser=<jeton>
  const [resetToken, setResetToken] = useState(() => {
    try { return new URLSearchParams(window.location.hash.split('?')[1] || '').get('reinitialiser') || ''; }
    catch { return ''; }
  });
  const [showAuth, setShowAuth] = useState(() => !!resetToken);
  // Lien de confirmation de l'adresse reçu par e-mail : #/?verifier=<jeton>
  const [verifyToken] = useState(() => {
    try { return new URLSearchParams(window.location.hash.split('?')[1] || '').get('verifier') || ''; }
    catch { return ''; }
  });
  const { refreshUser } = useAuth();
  const toast = useToast();

  // Action réservée aux comptes (favoris…) : message puis fenêtre de connexion
  useEffect(() => {
    const onAuthRequired = (e) => {
      if (e.detail) toast(e.detail, 'info');
      setShowAuth(true);
    };
    window.addEventListener('alim:auth-required', onAuthRequired);
    return () => window.removeEventListener('alim:auth-required', onAuthRequired);
  }, [toast]);

  // Les jetons ne restent pas dans l'adresse (historique, partage d'écran)
  useEffect(() => {
    if (!resetToken && !verifyToken) return;
    const [path, qs] = window.location.hash.replace(/^#/, '').split('?');
    const params = new URLSearchParams(qs || '');
    params.delete('reinitialiser');
    params.delete('verifier');
    const rest = params.toString();
    window.history.replaceState(null, '', `#${path || '/'}${rest ? `?${rest}` : ''}`);
  }, [resetToken, verifyToken]);

  // Confirmation de l'adresse : une seule tentative, au chargement (le jeton
  // est à usage unique : en StrictMode, un second appel répondrait « expiré »)
  const verifyDone = useRef(false);
  useEffect(() => {
    if (!verifyToken || verifyDone.current) return;
    verifyDone.current = true;
    authApi.verifyEmail(verifyToken)
      .then(() => { toast('Adresse confirmée : vous pouvez proposer recettes, photos et avis.'); return refreshUser(); })
      .catch((err) => toast(err.message, 'error', 8000));
  }, [verifyToken]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="app-container">
      <Navbar onAuthClick={() => setShowAuth(true)} />
      <VerifyEmailBanner />
      <TermsBanner />

      <main className="app-main">
        <PageDispatcher onAuthClick={() => setShowAuth(true)} />
      </main>

      {/* Les photos sous licence Creative Commons imposent de citer leurs
          auteurs : le lien doit rester accessible depuis toutes les pages. */}
      <footer className="app-footer">
        <span>VEGALIM</span>
        <span aria-hidden="true">·</span>
        <Link to="/credits" className="app-footer-link">Crédits et sources</Link>
        <span aria-hidden="true">·</span>
        <Link to="/faq" className="app-footer-link">FAQ</Link>
        <span aria-hidden="true">·</span>
        <Link to="/mentions-legales" className="app-footer-link">Mentions légales</Link>
        <span aria-hidden="true">·</span>
        <Link to="/confidentialite" className="app-footer-link">Confidentialité</Link>
        <span aria-hidden="true">·</span>
        <Link to="/conditions" className="app-footer-link">Conditions</Link>
        <span aria-hidden="true">·</span>
        <Link to="/premium" className="app-footer-link">Formules</Link>
        <span aria-hidden="true">·</span>
        <Link to="/proposer" className="app-footer-link">Proposer une recette</Link>
        <span aria-hidden="true">·</span>
        {/* Pages indexables servies par le backend (hors routeur en dièse) */}
        <a href="/idees" className="app-footer-link">Idées de recettes</a>
      </footer>

      {showAuth && <AuthModal initialToken={resetToken} onClose={() => { setShowAuth(false); setResetToken(''); }} />}
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <RouterProvider>
        <AuthProvider>
          <ToastProvider>
            <FavoritesProvider>
              <AppInner />
            </FavoritesProvider>
          </ToastProvider>
        </AuthProvider>
      </RouterProvider>
    </ThemeProvider>
  );
}
