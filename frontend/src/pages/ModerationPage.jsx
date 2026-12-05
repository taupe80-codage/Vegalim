/**
 * ModerationPage.jsx — Relecture des recettes proposées (/moderation).
 *
 * Réservée aux comptes dont l'email figure dans ADMIN_EMAILS. File d'attente
 * par statut (la plus ancienne d'abord), aperçu fidèle, vérifications
 * automatiques, rattachement des ingrédients hors catalogue, puis : publier,
 * demander des corrections, refuser ou retirer une recette publiée.
 */

import { useEffect, useState } from 'react';
import { apiUrl, contentReports, contributions, ingredientCorrections, photoProposals, planning, reviews } from '../api';
import { fmt } from '../ingredientSheet';
import { useAuth } from '../AuthContext';
import { Link } from '../Router';
import { useToast } from '../ToastContext';
import { formFromServer, toPayload } from '../contribution';
import { ChecksPanel, IngredientPicker, RecipePreview, StatusBadge } from '../components/ContributionParts';
import { StarDisplay } from '../components/Reviews';
import { euros } from '../formatIngredientQty';

const TABS = [
  { value: 'submitted',         label: 'À relire' },
  { value: 'changes_requested', label: 'Renvoyées' },
  { value: 'published',         label: 'Publiées' },
  { value: 'rejected',          label: 'Refusées' },
  { value: 'reviews:reported',  label: 'Avis signalés' },
  { value: 'reviews:hidden',    label: 'Avis masqués' },
  { value: 'reports:open',      label: 'Signalements' },
  { value: 'reports:closed',    label: 'Signalements traités' },
  { value: 'photos:submitted',  label: 'Photos à relire' },
  { value: 'photos:approved',   label: 'Photos publiées' },
  { value: 'corrections:submitted', label: 'Corrections à relire' },
  { value: 'corrections:accepted',  label: 'Corrections appliquées' },
  { value: 'prices:submitted',      label: 'Prix à relire' },
  { value: 'prices:accepted',       label: 'Prix appliqués' },
];

const TEMPLATES = [
  { label: 'Quantités', text: 'Merci pour votre recette ! Pouvez-vous préciser les quantités de chaque ingrédient (en grammes ou en cuillères) ?' },
  { label: 'Étapes', text: 'Merci ! Les étapes gagneraient à être plus détaillées : temps de cuisson, feu, repères visuels.' },
  { label: 'Vegan', text: 'La recette est annoncée vegan mais contient un ingrédient d\'origine animale : remplacez-le ou annoncez-la végétarienne.' },
  { label: 'Photo', text: 'La photo ne montre pas le plat ou n\'est pas de vous : remplacez-la par une photo de votre réalisation, ou retirez-la.' },
  { label: 'Copie', text: 'Cette recette semble reprise d\'un livre ou d\'un site : nous ne publions que des recettes personnelles.' },
  { label: 'Doublon', text: 'Une recette très proche est déjà publiée : précisez ce qui rend la vôtre différente (ingrédient, technique, origine).' },
];

function Review({ id, onDone }) {
  const toast = useToast();
  const [sub, setSub]       = useState(null);
  const [form, setForm]     = useState(null);
  const [options, setOptions] = useState(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy]     = useState(false);
  const [error, setError]   = useState('');

  const load = () => contributions.review(id)
    .then(s => { setSub(s); setForm(formFromServer(s.is_revision ? s.revision.data : s.data)); })
    .catch(e => setError(e.message));

  // Autre proposition ouverte : on repart d'une fiche vide pendant le rendu,
  // l'effet ne fait plus que charger
  const [shownId, setShownId] = useState(id);
  if (id !== shownId) { setShownId(id); setSub(null); setMessage(''); }
  useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { contributions.options().then(setOptions).catch(() => {}); }, []);

  if (error) return <p className="ct-error" role="alert">{error}</p>;
  if (!sub || !form) return <p className="ct-muted">Chargement…</p>;

  const a = sub.analysis;
  const isRevision = !!sub.is_revision;
  const pending = sub.status === 'submitted' || (isRevision && sub.revision?.status === 'submitted');
  const unmatched = form.ingredients.map((ing, i) => ({ ing, i })).filter(x => (x.ing.name || '').trim() && !x.ing.ingredient_id);

  const run = async (fn, okMsg) => {
    setBusy(true);
    try {
      await fn();
      toast(okMsg);
      onDone();
    } catch (e) {
      toast(e.message || 'Action impossible', 'error');
    } finally {
      setBusy(false);
    }
  };

  const mapIngredient = async (i, it) => {
    const next = { ...form, ingredients: form.ingredients.map((x, k) => (k === i ? { ...x, ingredient_id: it.id } : x)) };
    setForm(next);
    try {
      await contributions.modSave(id, toPayload(next));
      await load();
      toast(`« ${form.ingredients[i].name} » rattaché à ${it.name_fr}`, 'info');
    } catch (e) { toast(e.message, 'error'); }
  };

  return (
    <div className="ct-review">
      <div className="ct-review-head">
        <div>
          <h2 className="ct-review-title">{sub.title || 'Sans titre'}</h2>
          <p className="ct-muted">
            Par <strong>{sub.author_name || '—'}</strong> ({sub.user_email})
            {sub.author_published > 0 && ` · ${sub.author_published} recette${sub.author_published > 1 ? 's' : ''} déjà publiée${sub.author_published > 1 ? 's' : ''}`}
          </p>
        </div>
        <span className="ct-badges">
          <StatusBadge status={sub.status} label={sub.status_label} />
          {sub.revision && <StatusBadge status={sub.revision.status === 'changes_requested' ? 'changes_requested' : 'submitted'} label={sub.revision.status_label} />}
        </span>
      </div>
      {isRevision && (
        <div className="ct-banner ct-banner--changes_requested">
          <span>
            Modification d'une recette publiée
            {sub.revision.changes?.length > 0 && <> — modifié : <strong>{sub.revision.changes.join(', ')}</strong></>}.
            {' '}La version en ligne reste affichée tant que vous ne publiez pas.
          </span>
          <Link to={`/recette/${sub.published_recipe_id}`}>Comparer avec la version en ligne</Link>
        </div>
      )}

      <div className="ct-layout">
        <div className="ct-main">
          {unmatched.length > 0 && pending && (
            <section className="ct-card ct-card--warn">
              <h3 className="ct-card-title">Ingrédients à rattacher au catalogue</h3>
              <p className="ct-hint">La publication attend que chaque ingrédient soit reconnu (nutrition, allergènes, régime).</p>
              {unmatched.map(({ ing, i }) => (
                <div key={i} className="ct-map-row">
                  <span className="ct-map-name">« {ing.name} »</span>
                  <IngredientPicker
                    inputId={`ct-map-${i}`}
                    value={ing._search ?? ing.name}
                    matched={false}
                    onChange={v => setForm(f => ({ ...f, ingredients: f.ingredients.map((x, k) => (k === i ? { ...x, _search: v } : x)) }))}
                    onPick={it => mapIngredient(i, it)}
                  />
                </div>
              ))}
            </section>
          )}
          <RecipePreview form={form} options={options}
            photoUrl={isRevision ? sub.revision.photo_url : sub.photo_url}
            authorName={isRevision ? sub.revision.author_name : sub.author_name} analysis={a} />
        </div>
        <aside className="ct-side">
          <ChecksPanel analysis={a} compact />
          <section className="ct-card ct-decision">
            <h3 className="ct-card-title">Décision</h3>
            <label htmlFor="ct-mod-msg" className="ct-label">Message à l'auteur</label>
            <div className="ct-templates">
              {TEMPLATES.map(t => (
                <button key={t.label} type="button" className="ct-btn ct-btn--sm" onClick={() => setMessage(t.text)}>{t.label}</button>
              ))}
            </div>
            <textarea id="ct-mod-msg" className="ct-input" rows={4} value={message} maxLength={1500}
              placeholder="Obligatoire pour renvoyer ou refuser ; facultatif pour publier (mot de remerciement)."
              onChange={e => setMessage(e.target.value)} />
            <div className="ct-actions ct-actions--col">
              {pending && (
                <>
                  <button type="button" className="ct-btn ct-btn--primary" disabled={busy || !a.ready || a.unmatched.length > 0}
                    onClick={() => run(() => contributions.publish(id, message), isRevision ? 'Modification publiée' : 'Recette publiée')}>
                    {isRevision ? 'Publier la modification' : 'Publier'}
                  </button>
                  <button type="button" className="ct-btn" disabled={busy || message.trim().length < 10}
                    onClick={() => run(() => contributions.requestChanges(id, message), 'Renvoyée à l\'auteur')}>Demander des corrections</button>
                </>
              )}
              {(pending || sub.status === 'changes_requested' || sub.revision?.status === 'changes_requested') && (
                <button type="button" className="ct-btn ct-btn--danger" disabled={busy || message.trim().length < 10}
                  onClick={() => run(() => contributions.reject(id, message), isRevision ? 'Modification refusée' : 'Recette refusée')}>
                  {isRevision ? 'Refuser la modification' : 'Refuser'}
                </button>
              )}
              {sub.status === 'published' && !pending && (
                <>
                  <Link to={`/recette/${sub.published_recipe_id}`} className="ct-btn">Voir la fiche</Link>
                  <button type="button" className="ct-btn ct-btn--danger" disabled={busy || message.trim().length < 10}
                    onClick={() => run(() => contributions.unpublish(id, message), 'Recette retirée et renvoyée')}>Retirer et renvoyer à l'auteur</button>
                </>
              )}
            </div>
            {pending && (!a.ready || a.unmatched.length > 0) && (
              <p className="ct-hint">Publication possible une fois les points bloquants levés et les ingrédients rattachés.</p>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}

function ReviewModeration({ status }) {
  const toast = useToast();
  const [data, setData] = useState(null);
  const load = () => reviews.modList(status).then(setData).catch(e => toast(e.message, 'error'));
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (fn, msg) => {
    try { await fn(); toast(msg); load(); } catch (e) { toast(e.message, 'error'); }
  };
  if (!data) return <p className="ct-muted">Chargement…</p>;
  if (!data.results.length) return <p className="ct-muted ct-empty">Rien à afficher ici.</p>;
  return (
    <ul className="ct-list">
      {data.results.map(r => (
        <li key={r.id} className="ct-review-card">
          <div className="rv-item-head">
            <StarDisplay value={r.rating} size={14} label={`${r.rating} sur 5`} />
            <strong>{r.author_name}</strong>
            <span className="rv-date">({r.user_email}) · {new Date(r.created_at).toLocaleDateString('fr-FR')}</span>
          </div>
          <p className="ct-muted">Sur <Link to={`/recette/${r.recipe_id}`}>{r.recipe_title}</Link></p>
          <p className="rv-comment">{r.comment || <em>(note sans commentaire)</em>}</p>
          {r.author_reply && (
            <div className="rv-reply">
              <p className="rv-reply-head">Réponse de l'auteur de la recette</p>
              <p className="rv-comment">{r.author_reply}</p>
              <button type="button" className="rv-link rv-link--muted" onClick={() => act(() => reviews.modDeleteReply(r.id), 'Réponse retirée')}>Retirer la réponse</button>
            </div>
          )}
          {r.report_count > 0 && (
            <p className="ct-muted">
              {r.report_count} signalement{r.report_count > 1 ? 's' : ''} : {Object.entries(r.reasons).map(([k, v]) => `${k} (${v})`).join(', ')}
            </p>
          )}
          <div className="ct-actions">
            {status === 'reported'
              ? <button type="button" className="ct-btn ct-btn--sm" onClick={() => act(() => reviews.modHide(r.id), 'Avis masqué')}>Masquer</button>
              : null}
            <button type="button" className="ct-btn ct-btn--sm" onClick={() => act(() => reviews.modRestore(r.id), 'Avis rétabli')}>
              {status === 'reported' ? 'Garder (ignorer les signalements)' : 'Rétablir'}
            </button>
            <button type="button" className="ct-btn ct-btn--sm ct-btn--danger" onClick={() => act(() => reviews.modDelete(r.id), 'Avis supprimé')}>Supprimer</button>
          </div>
        </li>
      ))}
    </ul>
  );
}

// Signalements de recettes et de photos : la décision et sa raison sont envoyées
// à la personne qui a signalé (règlement sur les services numériques, art. 16).
// Retirer le contenu se fait avec les onglets Photos publiées / Publiées.
function ReportModeration({ status, onChange }) {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [notes, setNotes] = useState({});
  const load = () => contentReports.modList(status).then(setData).catch(e => toast(e.message, 'error'));
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps
  const decide = async (id, decision) => {
    try {
      await contentReports.decide(id, decision, notes[id] || '');
      toast('Décision envoyée');
      load();
      onChange?.();
    } catch (e) { toast(e.message, 'error'); }
  };
  if (!data) return <p className="ct-muted">Chargement…</p>;
  if (!data.results.length) return <p className="ct-muted ct-empty">Rien à afficher ici.</p>;
  return (
    <ul className="ct-list">
      {data.results.map(r => (
        <li key={r.id} className="ct-review-card">
          <div className="rv-item-head">
            <strong>{r.kind === 'photo' ? 'Photo' : 'Recette'}</strong>
            <span className="rv-date">· {r.reason_label} · {r.user_email || 'compte supprimé'} · {new Date(r.created_at).toLocaleDateString('fr-FR')}</span>
          </div>
          <p className="ct-muted">Sur <Link to={`/recette/${r.recipe_id}`}>{r.recipe_title}</Link></p>
          <p className="rv-comment">{r.details}</p>
          {status === 'open' ? (
            <>
              <label className="ct-label" htmlFor={`rp-note-${r.id}`}>Raison de la décision (envoyée à la personne qui a signalé)</label>
              <textarea id={`rp-note-${r.id}`} className="ct-input" rows={2} maxLength={1500} value={notes[r.id] || ''}
                onChange={e => setNotes(n => ({ ...n, [r.id]: e.target.value }))} />
              <div className="ct-actions">
                <button type="button" className="ct-btn ct-btn--sm ct-btn--danger" onClick={() => decide(r.id, 'removed')}>
                  Contenu retiré ou corrigé
                </button>
                <button type="button" className="ct-btn ct-btn--sm" onClick={() => decide(r.id, 'kept')}>
                  Laissé en ligne
                </button>
              </div>
            </>
          ) : (
            <p className="ct-muted">
              {r.decision === 'removed' ? 'Retiré ou corrigé' : 'Laissé en ligne'}
              {r.decided_at && ` le ${new Date(r.decided_at).toLocaleDateString('fr-FR')}`} : {r.decision_note}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

function PhotoModeration({ status, onChange }) {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [notes, setNotes] = useState({});
  const load = () => photoProposals.queue(status).then(setData).catch(e => toast(e.message, 'error'));
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (fn, msg) => {
    try { await fn(); toast(msg); load(); onChange?.(); } catch (e) { toast(e.message, 'error'); }
  };
  if (!data) return <p className="ct-muted">Chargement…</p>;
  if (!data.results.length) return <p className="ct-muted ct-empty">Rien à afficher ici.</p>;
  return (
    <ul className="ct-list">
      {data.results.map(p => {
        const note = notes[p.id] || '';
        const setNote = (v) => setNotes(n => ({ ...n, [p.id]: v }));
        return (
          <li key={p.id} className="ct-review-card">
            <div className="rv-item-head">
              <strong>{p.author_name}</strong>
              <span className="rv-date">({p.user_email || 'compte supprimé'}) · {new Date(p.created_at).toLocaleDateString('fr-FR')}</span>
            </div>
            <p className="ct-muted">Pour <Link to={`/recette/${p.recipe_id}`}>{p.recipe_title}</Link></p>
            <div className="pp-mod-photos">
              <figure>
                <a href={apiUrl(p.photo_url)} target="_blank" rel="noreferrer"><img src={apiUrl(p.photo_url)} alt={`Photo proposée pour ${p.recipe_title}`} /></a>
                <figcaption>{status === 'approved' ? 'Photo publiée' : 'Photo proposée'}</figcaption>
              </figure>
              {status === 'submitted' && (
                <figure>
                  {p.current_photo_url
                    ? <img src={apiUrl(p.current_photo_url)} alt={`Photo actuelle de ${p.recipe_title}`} />
                    : <div className="pp-none ct-muted">Pas de photo</div>}
                  <figcaption>{p.current_is_member_photo ? "Photo actuelle (d'un membre)" : 'Photo actuelle'}</figcaption>
                </figure>
              )}
            </div>
            <p className="ct-muted">Vérifier : c'est bien ce plat, sans viande ni poisson, sans personne reconnaissable, sans texte ni filigrane.</p>
            <label className="ct-label" htmlFor={`pp-note-${p.id}`}>Message au membre {status === 'submitted' ? '(obligatoire pour refuser)' : '(obligatoire pour retirer)'}</label>
            <textarea id={`pp-note-${p.id}`} className="ct-input" rows={2} value={note} maxLength={1500}
              onChange={e => setNote(e.target.value)} />
            <div className="ct-actions">
              {status === 'submitted' ? (
                <>
                  <button type="button" className="ct-btn ct-btn--sm ct-btn--primary"
                    onClick={() => act(() => photoProposals.approve(p.id, note), 'Photo publiée')}>
                    {p.current_photo_url ? 'Publier (remplace la photo actuelle)' : 'Publier'}
                  </button>
                  <button type="button" className="ct-btn ct-btn--sm ct-btn--danger"
                    onClick={() => act(() => photoProposals.reject(p.id, note), 'Photo refusée')}>Refuser</button>
                </>
              ) : (
                <button type="button" className="ct-btn ct-btn--sm ct-btn--danger"
                  onClick={() => act(() => photoProposals.unpublish(p.id, note), 'Photo retirée')}>Retirer du site</button>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

// Corrections des fiches ingrédients (source à l'appui)
// Prix des paquets proposés par les membres (page Courses) : rien ne touche le
// catalogue partagé avant d'être appliqué ici (revue de sécurité 2026-11-27).
function PriceModeration({ status, onChange }) {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [notes, setNotes] = useState({});
  const load = () => planning.priceQueue(status).then(setData).catch(e => toast(e.message, 'error'));
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (fn, msg) => {
    try { await fn(); toast(msg); load(); onChange?.(); } catch (e) { toast(e.message, 'error'); }
  };
  if (!data) return <p className="ct-muted">Chargement…</p>;
  if (!data.results.length) return <p className="ct-muted ct-empty">Rien à afficher ici.</p>;
  return (
    <ul className="ct-list">
      {data.results.map(p => {
        const ratio = p.old_price > 0 ? p.new_price / p.old_price : null;
        return (
          <li key={p.id} className="ct-review-card">
            <div className="rv-item-head">
              <strong>{p.ingredient_key}</strong> · {p.package_label}
              <span className="rv-date">({p.user_email || 'compte supprimé'}) · {new Date(p.created_at).toLocaleDateString('fr-FR')}</span>
            </div>
            <p>{euros(p.old_price)} € → <strong>{euros(p.new_price)} €</strong>
              {ratio && <span className="ct-muted"> (×{ratio.toFixed(2).replace('.', ',')})</span>}</p>
            {p.moderator_note && status !== 'submitted' && <p className="ct-muted">Note : {p.moderator_note}</p>}
            {status === 'submitted' && (
              <>
                <p className="ct-muted">Vérifier : même conditionnement, prix courant en magasin, pas une promotion ponctuelle.</p>
                <label className="ct-label" htmlFor={`pp-note-${p.id}`}>Note (facultative)</label>
                <textarea id={`pp-note-${p.id}`} className="ct-input" rows={1} maxLength={1500} value={notes[p.id] || ''}
                  onChange={e => setNotes(n => ({ ...n, [p.id]: e.target.value }))} />
                <div className="ct-actions">
                  <button type="button" className="ct-btn ct-btn--sm ct-btn--primary"
                    onClick={() => act(() => planning.priceAccept(p.id, notes[p.id] || ''), 'Prix appliqué au catalogue')}>
                    Appliquer le prix
                  </button>
                  <button type="button" className="ct-btn ct-btn--sm"
                    onClick={() => act(() => planning.priceReject(p.id, notes[p.id] || ''), 'Proposition refusée')}>
                    Refuser
                  </button>
                </div>
              </>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function CorrectionModeration({ status, onChange }) {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [notes, setNotes] = useState({});
  const load = () => ingredientCorrections.queue(status).then(setData).catch(e => toast(e.message, 'error'));
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (fn, msg) => {
    try { await fn(); toast(msg); load(); onChange?.(); } catch (e) { toast(e.message, 'error'); }
  };
  if (!data) return <p className="ct-muted">Chargement…</p>;
  if (!data.results.length) return <p className="ct-muted ct-empty">Rien à afficher ici.</p>;
  return (
    <ul className="ct-list">
      {data.results.map(c => {
        const note = notes[c.id] || '';
        const setNote = (v) => setNotes(n => ({ ...n, [c.id]: v }));
        const other = c.field === 'other';
        return (
          <li key={c.id} className="ct-review-card">
            <div className="rv-item-head">
              <strong><Link to={`/ingredient/${c.ingredient_id}`}>{c.ingredient_name}</Link></strong>
              <span className="rv-date">({c.user_email || 'compte supprimé'}) · {new Date(c.created_at).toLocaleDateString('fr-FR')}</span>
            </div>
            {other ? (
              <p><strong>Autre information :</strong> {c.comment}</p>
            ) : (
              <table className="ig-table ic-mod-table">
                <tbody>
                  <tr><th scope="row">{c.field_label} (pour 100 g)</th>
                    <td>{fmt(c.current_value)} → <strong>{fmt(c.proposed_value)}</strong> {c.unit}</td></tr>
                  {c.value_now != null && Math.abs(c.value_now - (c.current_value ?? NaN)) > 1e-9 && (
                    <tr><th scope="row">Valeur actuelle</th><td>{fmt(c.value_now)} {c.unit} (a changé depuis l'envoi)</td></tr>
                  )}
                  <tr><th scope="row">Base</th><td>
                    {c.base_source?.url
                      ? <a href={c.base_source.url} target="_blank" rel="noreferrer">{c.base_source.name}{c.base_source.id ? `, code ${c.base_source.id}` : ''} ↗</a>
                      : c.base_source?.name}
                  </td></tr>
                </tbody>
              </table>
            )}
            <p><strong>Source du membre :</strong> {c.source_url
              ? <a href={c.source_url} target="_blank" rel="noreferrer noopener">{c.source_ref} ↗</a> : c.source_ref}</p>
            {!other && c.comment && <p className="ct-muted">« {c.comment} »</p>}
            {c.moderator_note && status !== 'submitted' && <p className="ct-muted">Note : {c.moderator_note}</p>}
            <p className="ct-muted">
              Vérifier : la source parle bien du même produit et du même état (cru, cuit, sec), pour 100 g, dans la même unité.
            </p>
            <label className="ct-label" htmlFor={`ic-note-${c.id}`}>
              Message au membre {status === 'submitted' ? '(obligatoire pour refuser)' : '(obligatoire pour annuler)'}
            </label>
            <textarea id={`ic-note-${c.id}`} className="ct-input" rows={2} value={note} maxLength={1500}
              onChange={e => setNote(e.target.value)} />
            <div className="ct-actions">
              {status === 'submitted' ? (
                <>
                  <button type="button" className="ct-btn ct-btn--sm ct-btn--primary"
                    onClick={() => act(() => ingredientCorrections.accept(c.id, note),
                      other ? 'Remarque retenue' : 'Correction appliquée : recalcul des recettes qui l’utilisent en cours')}>
                    {other ? 'Retenir (à traiter à la main)' : 'Appliquer la correction'}
                  </button>
                  <button type="button" className="ct-btn ct-btn--sm ct-btn--danger"
                    onClick={() => act(() => ingredientCorrections.reject(c.id, note), 'Correction refusée')}>Refuser</button>
                </>
              ) : !other && (
                <button type="button" className="ct-btn ct-btn--sm ct-btn--danger"
                  onClick={() => act(() => ingredientCorrections.revert(c.id, note), 'Correction annulée : recalcul des recettes en cours')}>Annuler la correction</button>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export default function ModerationPage({ onAuthClick }) {
  const { user, loading: authLoading } = useAuth();
  const [tab, setTab]       = useState('submitted');
  const [data, setData]     = useState(null);
  const [selected, setSelected] = useState(null);
  const [error, setError]   = useState('');

  const reviewTab = tab.startsWith('reviews:');
  const photoTab = tab.startsWith('photos:');
  const correctionTab = tab.startsWith('corrections:');
  const priceTab = tab.startsWith('prices:');
  const reportTab = tab.startsWith('reports:');
  const otherTab = reviewTab || photoTab || correctionTab || priceTab || reportTab;
  const [reportCounts, setReportCounts] = useState(null);
  const loadReportCounts = () => contentReports.modList('open').then(r => setReportCounts(r.counts)).catch(() => {});
  const [priceCounts, setPriceCounts] = useState(null);
  const loadPriceCounts = () => planning.priceQueue('submitted').then(r => setPriceCounts(r.counts)).catch(() => {});
  const [correctionCounts, setCorrectionCounts] = useState(null);
  const loadCorrectionCounts = () => ingredientCorrections.queue('submitted').then(r => setCorrectionCounts(r.counts)).catch(() => {});
  const [reviewCounts, setReviewCounts] = useState(null);
  const [photoCounts, setPhotoCounts] = useState(null);
  const loadPhotoCounts = () => photoProposals.queue('submitted').then(r => setPhotoCounts(r.counts)).catch(() => {});

  const load = (status = tab) => {
    reviews.modList('reported').then(r => setReviewCounts(r.counts)).catch(() => {});
    loadPhotoCounts();
    loadCorrectionCounts();
    loadPriceCounts();
    loadReportCounts();
    if (status.startsWith('reviews:') || status.startsWith('photos:') || status.startsWith('corrections:')
        || status.startsWith('prices:') || status.startsWith('reports:')) return;
    contributions.queue(status)
      .then(res => {
        setError('');
        setData(res);
        if (!res.results.some(r => r.id === selected)) setSelected(res.results[0]?.id || null);
      })
      .catch(e => setError(e.message));
  };

  useEffect(() => { if (user?.is_moderator) load(tab); }, [user, tab]); // eslint-disable-line react-hooks/exhaustive-deps

  const header = (
    <header className="page-header">
      <h1 className="page-title"><span className="page-icon" aria-hidden="true">🛡</span> Modération des recettes</h1>
      <p className="page-sub">Relisez les recettes proposées et leurs modifications, rattachez les ingrédients hors catalogue, puis publiez ou renvoyez à l'auteur. Les avis signalés, les recettes et photos signalées, les photos de plats et les corrections des fiches ingrédients proposées par les membres arrivent aussi ici.</p>
    </header>
  );

  if (authLoading) return <div className="ct-page">{header}</div>;
  if (!user) {
    return <div className="ct-page">{header}<button type="button" className="ct-btn ct-btn--primary" onClick={onAuthClick}>Se connecter</button></div>;
  }
  if (!user.is_moderator) {
    return <div className="ct-page">{header}<p className="ct-error" role="alert">Cette page est réservée à l'équipe de modération.</p></div>;
  }

  return (
    <div className="ct-page ct-page--wide">
      {header}
      <div className="ct-tabs" role="tablist" aria-label="Statut">
        {TABS.map(t => (
          <button key={t.value} type="button" role="tab" aria-selected={tab === t.value}
            className={tab === t.value ? 'is-on' : ''} onClick={() => { setTab(t.value); setSelected(null); }}>
            {t.label}
            {(() => {
              const n = t.value.startsWith('reviews:') ? reviewCounts?.[t.value.slice(8)]
                : t.value.startsWith('photos:') ? photoCounts?.[t.value.slice(7)]
                : t.value.startsWith('corrections:') ? correctionCounts?.[t.value.slice(12)]
                : t.value.startsWith('prices:') ? priceCounts?.[t.value.slice(7)]
                : t.value.startsWith('reports:') ? (t.value === 'reports:open' ? reportCounts?.open : null)
                : data?.counts?.[t.value];
              return n ? <span className="ct-count-pill">{n}</span> : null;
            })()}
          </button>
        ))}
      </div>
      {error && <p className="ct-error" role="alert">{error}</p>}
      {reviewTab && <ReviewModeration status={tab.slice(8)} />}
      {photoTab && <PhotoModeration status={tab.slice(7)} onChange={loadPhotoCounts} />}
      {correctionTab && <CorrectionModeration status={tab.slice(12)} onChange={loadCorrectionCounts} />}
      {priceTab && <PriceModeration status={tab.slice(7)} onChange={loadPriceCounts} />}
      {reportTab && <ReportModeration status={tab.slice(8)} onChange={loadReportCounts} />}
      {!otherTab && data && data.results.length === 0 && <p className="ct-muted ct-empty">Rien à afficher ici.</p>}
      {!otherTab && data && data.results.length > 0 && (
        <div className="ct-mod-layout">
          <ul className="ct-queue" aria-label="Recettes">
            {data.results.map(s => (
              <li key={s.id}>
                <button type="button" className={`ct-queue-item ${selected === s.id ? 'is-on' : ''}`} onClick={() => setSelected(s.id)}>
                  <span className="ct-queue-title">{s.title || 'Sans titre'}</span>
                  {s.is_revision && <span className="ct-chip">Modification</span>}
                  <span className="ct-muted">{s.author_name || '—'} · {new Date(s.submitted_at || s.updated_at).toLocaleDateString('fr-FR')}</span>
                </button>
              </li>
            ))}
          </ul>
          <div>{selected && <Review id={selected} onDone={() => load(tab)} />}</div>
        </div>
      )}
    </div>
  );
}
