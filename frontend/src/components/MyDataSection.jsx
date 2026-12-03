/**
 * MyDataSection.jsx — « Mes données » dans le profil : télécharger ses données,
 * supprimer son compte (RGPD art. 15, 17 et 20).
 *
 * Le serveur savait déjà le faire (GET /profil/export, DELETE /auth/account),
 * mais l'appli n'offrait aucun bouton : la politique de confidentialité
 * renvoie ici depuis le 2026-11-27.
 */
import { useState } from 'react';
import { useAuth } from '../AuthContext';
import { useToast } from '../ToastContext';
import { auth as authApi, profile as profileApi } from '../api';
import { Link, navigate } from '../Router';
import { clearAll as clearHealthData } from '../healthStore';

export default function MyDataSection() {
  const { logout } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);

  const download = async () => {
    setBusy(true);
    try {
      const data = await profileApi.export();
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = 'vegalim-mes-donnees.json';
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      toast(e.message || 'Téléchargement impossible', 'error');
    } finally {
      setBusy(false);
    }
  };

  // Jetons volés ou appareil perdu : tous les jetons déjà émis sont refusés
  const logoutEverywhere = async () => {
    setBusy(true);
    try {
      await authApi.logoutAll();
      logout();
      toast('Déconnecté de tous les appareils.');
      navigate('/');
    } catch (e) {
      toast(e.message || 'Déconnexion impossible', 'error');
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!confirm) { setConfirm(true); return; }
    setBusy(true);
    try {
      await authApi.deleteAccount();
      clearHealthData();   // cycle et ménopause gardés dans ce navigateur
      logout();
      toast('Compte supprimé. Vos données ont été effacées.');
      navigate('/');
    } catch (e) {
      toast(e.message || 'Suppression impossible', 'error');
      setBusy(false);
    }
  };

  return (
    <section className="my-data-section" aria-labelledby="my-data-title" style={{ marginTop: 32 }}>
      <h2 id="my-data-title" className="profil-section-title" style={{ fontSize: 20, fontWeight: 600 }}>🔒 Mes données</h2>
      <p style={{ fontSize: 13, color: 'var(--txt2)' }}>
        Ce que VEGALIM garde sur vous et pourquoi : <Link to="/confidentialite">politique de confidentialité</Link>.
      </p>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
        <button type="button" onClick={download} disabled={busy} className="profil-clear-btn">
          ⬇ Télécharger mes données
        </button>
        <button type="button" onClick={logoutEverywhere} disabled={busy} className="profil-clear-btn">
          ⎋ Me déconnecter de tous les appareils
        </button>
        <button type="button" onClick={remove} disabled={busy} className="profil-clear-btn"
                style={confirm ? { color: 'var(--red)', borderColor: 'var(--red)' } : undefined}>
          {confirm ? '⚠️ Confirmer : supprimer définitivement mon compte' : '✕ Supprimer mon compte'}
        </button>
        {confirm && (
          <button type="button" onClick={() => setConfirm(false)} disabled={busy} className="profil-clear-btn">Annuler</button>
        )}
      </div>
      {confirm && (
        <p style={{ fontSize: 12, color: 'var(--txt2)', marginTop: 8 }}>
          Profil, données de santé, historique, avis et recettes en cours seront effacés tout de suite.
          Les photos déjà publiées restent en ligne sous votre pseudo.
        </p>
      )}
    </section>
  );
}
