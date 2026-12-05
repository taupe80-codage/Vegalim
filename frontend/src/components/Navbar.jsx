/**
 * Navbar.jsx — Navigation principale VEGALIM
 *
 * Axe 5 — Accessibilité :
 *  - aria-current="page" sur le lien actif
 *  - aria-label sur les boutons icon-only (logout, avatar)
 *  - aria-expanded + aria-controls sur le hamburger mobile
 */

import { useState } from 'react';
import { Link, useRouter } from '../Router';
import { useAuth } from '../AuthContext';
import { useTheme } from '../ThemeContext';
import { NotificationBell, useUnreadCount } from './Notifications';
import { canAccess, levelOf, pageAccess } from '../access';

// Icônes Unicode (pas émoji) — cohérent avec la typo Geist + le toggle ☼/☾
// Les Favoris sont accessibles via le menu Profil (◎)
const NAV_LINKS = [
  { to: '/',          label: 'Recettes',  icon: '✦'  },
  { to: '/frigo',     label: 'Mon frigo', icon: '🧊'  },
  { to: '/planning',  label: 'Planning',  icon: '▦'  },
  { to: '/courses',   label: 'Courses',   icon: '🛒'  },
  { to: '/nutrition', label: 'Nutrition', icon: '◉'  },
  { to: '/cycle',     label: 'Cycle',     icon: '🌑' },
  { to: '/astro',     label: 'Astro',     icon: '✨' },
  { to: '/fodmap',    label: 'FODMAP',    icon: '🌿' },
  { to: '/faq',       label: 'FAQ',       icon: '❓' },
];

export default function Navbar({ onAuthClick }) {
  const { page }               = useRouter();
  const { user, logout }       = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [menuOpen, setMenuOpen] = useState(false);
  const unread = useUnreadCount();

  // Pages hors de la formule du visiteur : grisées, avec la raison au survol
  const level = levelOf(user);
  const lockOf = (to) => {
    const required = pageAccess(to === '/' ? 'home' : to.replace('/', ''));
    if (canAccess(required, level)) return null;
    return required === 'premium' ? 'Fonction Premium' : 'Compte gratuit requis';
  };

  const isActive = (to) => {
    if (to === '/') return page === 'home' || page === 'recipe';
    return page === to.replace('/', '');
  };

  return (
    <header className="navbar">
      <div className="navbar-inner">
        {/* Logo avec icône */}
        <Link to="/" className="nav-logo">
          <span className="nav-logo-mark" aria-hidden="true">
            <svg viewBox="0 0 18 18" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M9 2C5.5 2 3 5 3 8.5C3 12 5.5 15 9 16C12.5 15 15 12 15 8.5C15 5 12.5 2 9 2Z" fill="white" fillOpacity="0.9"/>
              <path d="M9 5V11M6.5 7.5C7.5 6.5 8.5 6 9 6C9.5 6 10.5 6.5 11.5 7.5" stroke="rgba(26,107,61,0.7)" strokeWidth="1.5" strokeLinecap="round"/>
            </svg>
          </span>
          <span className="nav-logo-text">VEGA<span className="nav-logo-accent">LIM</span></span>
        </Link>

        {/* Links desktop */}
        <nav className="nav-links" aria-label="Navigation principale">
          {NAV_LINKS.map(({ to, label, icon }) => (
            <Link
              key={to}
              to={to}
              className={`nav-link ${isActive(to) ? 'nav-link--active' : ''} ${lockOf(to) ? 'nav-link--locked' : ''}`}
              aria-current={isActive(to) ? 'page' : undefined}
              title={lockOf(to) || undefined}
            >
              <span className="nav-link-icon" aria-hidden="true">{icon}</span>
              {label}
            </Link>
          ))}
        </nav>

        {/* Auth + Theme toggle */}
        <div className="nav-auth">
          <button
            className="nav-theme-toggle"
            onClick={toggleTheme}
            aria-label={theme === 'dark' ? 'Passer en mode clair' : 'Passer en mode sombre'}
            title={theme === 'dark' ? 'Mode clair' : 'Mode sombre'}
          >
            <span aria-hidden="true">{theme === 'dark' ? '☼' : '☾'}</span>
          </button>

          <Link
            to="/proposer"
            className={`nav-propose ${page === 'contribute' ? 'nav-propose--active' : ''}`}
            aria-current={page === 'contribute' ? 'page' : undefined}
            title="Proposer une recette vegan ou végétarienne"
            aria-label="Proposer une recette"
          >
            <span aria-hidden="true">＋</span><span className="nav-propose-label"> Proposer</span>
          </Link>

          {user && <NotificationBell count={unread} />}

          {user ? (
            <div className="nav-user">
              <Link
                to="/profil"
                className="nav-avatar"
                aria-label={`Profil de ${user.name || user.email}`}
              >
                <span aria-hidden="true">
                  {(user.name || user.email || '?')[0].toUpperCase()}
                </span>
              </Link>
              <button
                className="nav-logout"
                onClick={logout}
                aria-label="Se déconnecter"
                title="Déconnexion"
              >
                <span aria-hidden="true">⤫</span>
              </button>
            </div>
          ) : (
            <button className="nav-login-btn" onClick={onAuthClick}>
              Connexion
            </button>
          )}
        </div>

        {/* Hamburger mobile */}
        <button
          className={`nav-hamburger ${menuOpen ? 'open' : ''}`}
          onClick={() => setMenuOpen(!menuOpen)}
          aria-label={menuOpen ? 'Fermer le menu' : (unread ? `Ouvrir le menu — ${unread} notification${unread > 1 ? 's' : ''} non lue${unread > 1 ? 's' : ''}` : 'Ouvrir le menu')}
          aria-expanded={menuOpen}
          aria-controls="nav-mobile-menu"
        >
          <span aria-hidden="true" /><span aria-hidden="true" /><span aria-hidden="true" />
          {unread > 0 && !menuOpen && <span className="nt-badge nt-badge--burger" aria-hidden="true">{unread > 9 ? '9+' : unread}</span>}
        </button>
      </div>

      {/* Menu mobile */}
      {menuOpen && (
        <nav id="nav-mobile-menu" className="nav-mobile" aria-label="Navigation mobile">
          {NAV_LINKS.map(({ to, label, icon }) => (
            <Link
              key={to}
              to={to}
              className={`nav-mobile-link ${isActive(to) ? 'nav-link--active' : ''} ${lockOf(to) ? 'nav-link--locked' : ''}`}
              aria-current={isActive(to) ? 'page' : undefined}
              onClick={() => setMenuOpen(false)}
            >
              <span aria-hidden="true">{icon}</span> {label}
              {lockOf(to) === 'Fonction Premium' && <span className="premium-tag">Premium</span>}
            </Link>
          ))}
          <Link to="/proposer" className={`nav-mobile-link ${page === 'contribute' ? 'nav-link--active' : ''}`}
            onClick={() => setMenuOpen(false)}>
            <span aria-hidden="true">＋</span> Proposer une recette
          </Link>
          {user && (
            <Link to="/notifications" className={`nav-mobile-link ${page === 'notifications' ? 'nav-link--active' : ''}`}
              onClick={() => setMenuOpen(false)}>
              <span aria-hidden="true">🔔</span> Notifications{unread > 0 ? ` (${unread})` : ''}
            </Link>
          )}
          {user && (
            <Link to="/mes-recettes" className={`nav-mobile-link ${page === 'my-recipes' ? 'nav-link--active' : ''}`}
              onClick={() => setMenuOpen(false)}>
              <span aria-hidden="true">📒</span> Mes recettes proposées
            </Link>
          )}
          <Link to="/premium" className={`nav-mobile-link ${page === 'premium' ? 'nav-link--active' : ''}`}
            onClick={() => setMenuOpen(false)}>
            <span aria-hidden="true">★</span> Formules
          </Link>
          {user?.is_moderator && (
            <Link to="/moderation" className={`nav-mobile-link ${page === 'moderation' ? 'nav-link--active' : ''}`}
              onClick={() => setMenuOpen(false)}>
              <span aria-hidden="true">🛡</span> Modération
            </Link>
          )}
          {!user && (
            <button
              className="nav-login-btn"
              onClick={() => { setMenuOpen(false); onAuthClick(); }}
            >
              Connexion
            </button>
          )}
        </nav>
      )}
    </header>
  );
}
