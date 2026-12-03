/**
 * TermsBanner.jsx — Bandeau « acceptez les conditions d'utilisation ».
 *
 * Les comptes créés avant la case d'acceptation (2026-12-04), ou connectés
 * après une mise à jour des conditions (TERMS_VERSION dans backend/core/legal.py),
 * n'ont pas accepté la version en vigueur : le bandeau la leur présente et
 * enregistre leur accord, avec sa date.
 */
import { useState } from 'react';
import { useAuth } from '../AuthContext';
import { auth as authApi } from '../api';
import { Link } from '../Router';

export default function TermsBanner() {
  const { user, refreshUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  if (!user || user.terms_accepted !== false) return null;

  const accept = async () => {
    setBusy(true);
    try {
      await authApi.acceptTerms();
      await refreshUser();
    } catch (err) {
      setMessage(err.message);
      setBusy(false);
    }
  };

  return (
    <div className="verify-email-banner" role="status" aria-live="polite"
         style={{ padding: '10px 16px', fontSize: '14px' }}>
      <strong>{user.terms_version ? "Les conditions d'utilisation ont changé." : "Conditions d'utilisation"}</strong>{' '}
      Merci de lire les <Link to="/conditions">conditions d'utilisation</Link> et
      la <Link to="/confidentialite">politique de confidentialité</Link>, puis de les accepter pour continuer
      à utiliser votre compte.{' '}
      <button type="button" onClick={accept} disabled={busy} className="link-button">
        J'ai lu et j'accepte
      </button>
      {message && <span style={{ marginLeft: '8px' }}>{message}</span>}
    </div>
  );
}
