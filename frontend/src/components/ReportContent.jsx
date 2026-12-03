/**
 * ReportContent.jsx — « Signaler cette recette ou sa photo » (fiche recette).
 *
 * Règlement sur les services numériques, art. 16 : un moyen simple de signaler
 * un contenu, avec ses raisons. Un accusé de réception puis la décision de la
 * modération, motivée, arrivent dans les notifications (cloche). Les avis ont
 * leur propre bouton « Signaler » (Reviews.jsx).
 */
import { useState } from 'react';
import { useAuth } from '../AuthContext';
import { useToast } from '../ToastContext';
import { contentReports } from '../api';

const REPORT_REASONS = [
  ['illegal',   'Contenu illégal'],
  ['copyright', "Recette ou photo copiée (droit d'auteur)"],
  ['personal',  'Données personnelles ou personne reconnaissable'],
  ['offensive', 'Propos ou image choquants, haineux ou discriminatoires'],
  ['health',    'Information de santé dangereuse ou trompeuse'],
  ['wrong',     "Erreur (photo d'un autre plat, ingrédient d'origine animale…)"],
  ['other',     'Autre'],
];

export default function ReportContent({ recipeId, onAuthClick }) {
  const { user } = useAuth();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState('recipe');
  const [reason, setReason] = useState('wrong');
  const [details, setDetails] = useState('');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  if (sent) {
    return (
      <p className="report-content report-content--sent" role="status">
        Merci : votre signalement est enregistré. L'équipe de modération vous dira ce qu'elle a décidé
        dans vos notifications.
      </p>
    );
  }

  if (!open) {
    return (
      <div className="report-content">
        <button type="button" className="rv-link" onClick={() => (user ? setOpen(true) : onAuthClick?.())}>
          ⚑ Signaler cette recette ou sa photo
        </button>
      </div>
    );
  }

  const submit = async (e) => {
    e.preventDefault();
    if (details.trim().length < 10) {
      toast('Expliquez en quelques mots ce qui pose problème (10 caractères au moins).', 'error');
      return;
    }
    setBusy(true);
    try {
      await contentReports.create({ kind, recipe_id: recipeId, reason, details: details.trim() });
      setSent(true);
    } catch (err) {
      toast(err.message || 'Signalement impossible pour le moment', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="report-content report-content--open" onSubmit={submit}>
      <fieldset>
        <legend>Signaler un contenu</legend>
        <div className="report-content-kinds">
          <label><input type="radio" name="report-kind" checked={kind === 'recipe'} onChange={() => setKind('recipe')} /> La recette</label>
          <label><input type="radio" name="report-kind" checked={kind === 'photo'} onChange={() => setKind('photo')} /> Sa photo</label>
        </div>
        <label htmlFor="report-reason">Motif</label>
        <select id="report-reason" value={reason} onChange={e => setReason(e.target.value)}>
          {REPORT_REASONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <label htmlFor="report-details">Ce qui pose problème</label>
        <textarea id="report-details" rows={3} maxLength={2000} value={details}
          onChange={e => setDetails(e.target.value)}
          placeholder="Par exemple : la photo vient de tel site, ou l'étape 3 contient du poisson." />
        <p className="report-content-note">
          Signaler de bonne foi : un signalement abusif répété peut entraîner la suspension du compte.
        </p>
        <div className="report-content-actions">
          <button type="submit" className="frigo-search-btn" disabled={busy}>Envoyer le signalement</button>
          <button type="button" className="rv-link" onClick={() => setOpen(false)}>Annuler</button>
        </div>
      </fieldset>
    </form>
  );
}
