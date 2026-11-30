/**
 * VerifyEmailBanner.jsx — Bandeau « confirmez votre adresse ».
 *
 * Tant que l'adresse n'est pas confirmée, le compte sert (profil, menus,
 * courses) mais ne peut ni proposer de recette, de photo ou d'avis, ni
 * modérer : le serveur répond 403. Le bandeau dit pourquoi et permet de
 * redemander le lien (un envoi toutes les 10 minutes au plus).
 */
import { useState } from 'react';
import { useAuth } from '../AuthContext';
import { auth as authApi } from '../api';

export default function VerifyEmailBanner() {
  const { user, refreshUser, devVerificationToken } = useAuth();
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  if (!user || user.email_verified !== false) return null;

  const resend = async () => {
    setBusy(true);
    try {
      const r = await authApi.resendVerification();
      setMessage(r.message);
      if (r.email_verified) await refreshUser();
    } catch (err) {
      setMessage(err.message);
    } finally {
      setBusy(false);
    }
  };

  // Développement sans SMTP : l'API renvoie le jeton, on peut confirmer d'ici
  const confirmDev = async () => {
    setBusy(true);
    try {
      await authApi.verifyEmail(devVerificationToken);
      await refreshUser();
    } catch (err) {
      setMessage(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="verify-email-banner" role="status" aria-live="polite"
         style={{ padding: '10px 16px', fontSize: '14px' }}>
      <strong>Confirmez votre adresse</strong> ({user.email}) avec le lien reçu par e-mail
      pour proposer des recettes, des photos et des avis.{' '}
      <button type="button" onClick={resend} disabled={busy} className="link-button">
        Renvoyer le lien
      </button>
      {devVerificationToken && (
        <>
          {' · '}
          <button type="button" onClick={confirmDev} disabled={busy} className="link-button">
            Confirmer maintenant (développement)
          </button>
        </>
      )}
      {message && <span style={{ marginLeft: '8px' }}>{message}</span>}
    </div>
  );
}
