/**
 * PremiumPage.jsx — Les trois formules : sans compte, compte gratuit, Premium.
 *
 * Le paiement n'est pas encore branché : la page présente l'offre et dit
 * qu'elle arrive bientôt. Le plan Premium s'active à la main en attendant
 * (scripts/comptes_premium.py).
 */
import { useAuth } from '../AuthContext';
import { OFFER, levelOf } from '../access';
import { OfferList } from '../components/AccessGate';

const PLANS = [
  { key: 'public',  name: 'Sans compte',    price: 'Gratuit', intro: 'Pour chercher et cuisiner une recette.' },
  { key: 'account', name: 'Compte gratuit', price: 'Gratuit', intro: 'Tout ce qui est sans compte, plus :' },
  { key: 'premium', name: 'Premium',        price: 'Bientôt', intro: 'Tout le compte gratuit, plus :' },
];

export default function PremiumPage({ onAuthClick }) {
  const { user } = useAuth() || {};
  const level = levelOf(user);
  return (
    <div className="ct-page ag-page ag-page--wide">
      <header className="ag-header">
        <h1 className="ag-title">Les formules VEGALIM</h1>
        <p className="ag-lead">
          La recherche et les fiches recettes restent ouvertes à tous. Un compte gratuit garde votre
          profil, vos favoris et votre frigo ; le Premium ouvre l'organisation de la semaine,
          la nutrition et les outils de cuisine.
        </p>
      </header>
      <div className="ag-plans">
        {PLANS.map((p) => (
          <section key={p.key} className={`ct-card ag-plan ${p.key === 'premium' ? 'ag-plan--premium' : ''}`}
                   aria-labelledby={`ag-plan-${p.key}`}>
            <h2 id={`ag-plan-${p.key}`} className="ct-card-title">
              {p.name}
              {level === p.key && <span className="ag-current">Votre formule</span>}
            </h2>
            <p className="ag-price">{p.price}</p>
            <p className="ct-muted">{p.intro}</p>
            <OfferList items={OFFER[p.key]} />
          </section>
        ))}
      </div>
      <p className="ag-note">
        Le paiement en ligne n'est pas encore ouvert : l'abonnement Premium arrive bientôt.
      </p>
      {level === 'public' && (
        <div className="ag-actions">
          <button type="button" className="ct-btn ct-btn--primary" onClick={onAuthClick}>
            Créer un compte gratuit
          </button>
        </div>
      )}
    </div>
  );
}
