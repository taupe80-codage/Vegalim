/**
 * AccessGate.jsx — Remplace une page que le visiteur ne peut pas ouvrir.
 *
 * Sans compte : invitation à créer un compte gratuit (ou à se connecter).
 * Compte gratuit devant une page Premium : ce qu'apporte le Premium.
 * Les règles sont dans access.js ; le serveur applique les mêmes.
 */
import { Link } from '../Router';
import { OFFER } from '../access';

export function OfferList({ items }) {
  return (
    <ul className="ag-list">
      {items.map((t) => <li key={t}><span aria-hidden="true">✓</span> {t}</li>)}
    </ul>
  );
}

export default function AccessGate({ required, level, onAuthClick }) {
  const needsAccount = level === 'public';
  return (
    <div className="ct-page ag-page">
      <div className="ct-card ag-card">
        {needsAccount && required === 'account' && (
          <>
            <h1 className="ag-title">Créez votre compte gratuit</h1>
            <p className="ag-lead">Cette page demande un compte. Il est gratuit et vous donne :</p>
            <OfferList items={OFFER.account} />
          </>
        )}
        {needsAccount && required === 'premium' && (
          <>
            <h1 className="ag-title"><span className="ag-badge">Premium</span> Fonction du compte Premium</h1>
            <p className="ag-lead">
              Commencez par créer un compte gratuit : profil, favoris et Mon frigo sont inclus.
              Le Premium ajoute :
            </p>
            <OfferList items={OFFER.premium} />
          </>
        )}
        {!needsAccount && (
          <>
            <h1 className="ag-title"><span className="ag-badge">Premium</span> Fonction du compte Premium</h1>
            <p className="ag-lead">Votre compte gratuit ne comprend pas cette page. Le Premium ajoute :</p>
            <OfferList items={OFFER.premium} />
            <p className="ag-note">
              Le paiement en ligne n'est pas encore ouvert : l'abonnement Premium arrive bientôt.
            </p>
          </>
        )}
        <div className="ag-actions">
          {needsAccount && (
            <button type="button" className="ct-btn ct-btn--primary" onClick={onAuthClick}>
              Créer un compte ou se connecter
            </button>
          )}
          <Link to="/premium" className="ct-btn">Comparer les formules</Link>
          <Link to="/" className="ct-btn">Chercher une recette</Link>
        </div>
      </div>
    </div>
  );
}
