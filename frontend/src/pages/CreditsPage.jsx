/**
 * CreditsPage.jsx — Crédits des photos de recettes
 *
 * Les photos viennent de Wikimedia Commons et d'Openverse, sous licences
 * Creative Commons. Ces licences imposent de citer l'auteur, la licence et
 * la source : cette page est cette citation, et elle doit rester accessible.
 *
 * Les données sont lues au vol dans /images/recipes/_credits.json, le fichier
 * que le script scripts/fetch_recipe_images_free.py tient à jour. Rien à
 * regénérer à la main quand des photos changent.
 */

import { useEffect, useMemo, useState } from 'react';
import { Link, navigate } from '../Router';
import { photoProposals } from '../api';
import { licenseUrl, licenseTone } from '../photoLicense';

const CREDITS_URL = '/images/recipes/_credits.json';

// ── Sources des données ───────────────────────────────────────────────────────
// Les licences ouvertes de ces bases demandent de citer la source ; celle
// d'Open Food Facts (ODbL) demande en plus de signaler la licence de la base.

const DATA_SOURCES = [
  {
    name: 'Table CIQUAL 2025 — Anses',
    use: 'Composition nutritionnelle des ingrédients (source principale).',
    license: 'Licence Ouverte / Open Licence 2.0 (Etalab)',
    licenseUrl: 'https://www.etalab.gouv.fr/licence-ouverte-open-licence/',
    url: 'https://ciqual.anses.fr/',
  },
  {
    name: 'AGRIBALYSE 3.2 — ADEME',
    use: 'Empreinte carbone des ingrédients et des recettes.',
    license: 'Licence Ouverte / Open Licence 2.0 (Etalab)',
    licenseUrl: 'https://www.etalab.gouv.fr/licence-ouverte-open-licence/',
    url: 'https://agribalyse.ademe.fr/',
  },
  {
    name: 'FoodData Central — USDA',
    use: "Valeurs nutritionnelles absentes de CIQUAL (quelques ingrédients).",
    license: 'Domaine public (CC0 1.0)',
    licenseUrl: 'https://creativecommons.org/publicdomain/zero/1.0/',
    url: 'https://fdc.nal.usda.gov/',
  },
  {
    name: 'Fichier canadien sur les éléments nutritifs — Santé Canada',
    use: "Valeurs nutritionnelles absentes de CIQUAL (quelques ingrédients).",
    license: 'Licence du gouvernement ouvert – Canada',
    licenseUrl: 'https://ouvert.canada.ca/fr/licence-du-gouvernement-ouvert-canada',
    url: 'https://www.canada.ca/fr/sante-canada/services/aliments-nutrition/saine-alimentation/donnees-nutritionnelles.html',
  },
  {
    name: 'Open Food Facts et Open Prices',
    use: 'Prix indicatifs des ingrédients.',
    license: 'Open Database License (ODbL) 1.0',
    licenseUrl: 'https://opendatacommons.org/licenses/odbl/1-0/',
    url: 'https://prices.openfoodfacts.org/',
    note: "Les prix dérivés de ces bases restent sous licence ODbL : leur réutilisation doit citer Open Food Facts et rester sous la même licence.",
  },
];

// ── Page ──────────────────────────────────────────────────────────────────────

export default function CreditsPage() {
  const [credits, setCredits] = useState(null);
  const [error, setError]     = useState(null);
  const [query, setQuery]     = useState('');
  const [members, setMembers] = useState([]);   // photos des membres (relues par la modération)

  useEffect(() => {
    let annule = false;
    fetch(CREDITS_URL)
      .then(r => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then(data => { if (!annule) setCredits(data); })
      .catch(e => { if (!annule) setError(e.message); });
    photoProposals.credits().then(r => { if (!annule) setMembers(r.results || []); }).catch(() => {});
    return () => { annule = true; };
  }, []);

  const entries = useMemo(() => {
    if (!credits) return [];
    // une photo de membre remplace la photo d'origine : celle-ci n'est plus affichée
    const replaced = new Set(members.map(m => m.slug));
    return Object.entries(credits)
      .filter(([slug]) => !replaced.has(slug))
      .map(([slug, c]) => ({ slug, ...c }))
      .sort((a, b) => (a.recipe || a.slug).localeCompare(b.recipe || b.slug, 'fr'));
  }, [credits, members]);

  const q = query.toLowerCase().trim();
  const filtered = useMemo(() => {
    if (!q) return entries;
    return entries.filter(e =>
      (e.recipe || '').toLowerCase().includes(q)
      || (e.author || '').toLowerCase().includes(q)
      || (e.license || '').toLowerCase().includes(q)
      || (e.source || '').toLowerCase().includes(q)
    );
  }, [entries, q]);

  const licences = useMemo(() => {
    const n = {};
    for (const e of entries) n[e.license] = (n[e.license] || 0) + 1;
    return Object.entries(n).sort((a, b) => b[1] - a[1]);
  }, [entries]);

  return (
    <div className="credits-page">

      <div className="credits-hero">
        <div className="credits-hero-inner">
          <div className="credits-hero-badge">📷 Crédits</div>
          <h1 className="credits-hero-title">Crédits photos</h1>
          <p className="credits-hero-sub">
            Les photos de recettes de VEGALIM proviennent de Wikimedia Commons et d'Openverse,
            sous licences Creative Commons. Chaque auteur est cité ci-dessous, avec sa
            licence et la page d'origine de la photo.
          </p>

          <div className="credits-search-wrap">
            <span className="credits-search-icon" aria-hidden="true">🔍</span>
            <input
              type="search"
              className="credits-search"
              placeholder="Rechercher une recette, un auteur, une licence…"
              value={query}
              onChange={e => setQuery(e.target.value)}
              aria-label="Rechercher dans les crédits photos"
            />
            {query && (
              <button
                className="credits-search-clear"
                onClick={() => setQuery('')}
                aria-label="Effacer la recherche"
              >✕</button>
            )}
          </div>

          {entries.length > 0 && (
            <p className="credits-search-count">
              {q
                ? `${filtered.length} résultat${filtered.length > 1 ? 's' : ''} sur ${entries.length}`
                : `${entries.length} photos créditées`}
            </p>
          )}
        </div>
      </div>

      <div className="credits-body">

        {/* Ce que les licences imposent, dit simplement */}
        <section className="credits-note">
          <h2 className="credits-note-title">Réutiliser ces photos</h2>
          <p>
            Les licences Creative Commons autorisent la réutilisation, y compris
            commerciale, à condition de citer l'auteur, d'indiquer la licence et de
            renvoyer vers la source. Les licences marquées <strong>BY-SA</strong> ajoutent
            une obligation : une œuvre dérivée doit être partagée sous la même licence.
          </p>
          <p>
            Les photos du domaine public (<strong>CC0</strong>, <strong>Public domain</strong>)
            n'imposent rien, mais leurs auteurs sont cités ici aussi.
          </p>
          <p className="credits-note-other">
            Les recettes dont la photo n'apparaît pas dans cette liste utilisent des images
            Unsplash, dont la licence ne demande pas d'attribution, ou n'ont pas de photo :
            le site affiche alors un dégradé coloré à la place.
          </p>
        </section>

        {members.length > 0 && (
          <section className="credits-note" aria-labelledby="credits-members">
            <h2 id="credits-members" className="credits-note-title">Photos des membres</h2>
            <p>Ces photos ont été prises et proposées par des membres de VEGALIM, puis relues par l'équipe.
              Elles restent la propriété de leurs auteurs : merci de ne pas les réutiliser sans leur accord.</p>
            <ul>
              {members.map(m => (
                <li key={m.recipe_id}><Link to={`/recette/${m.recipe_id}`}>{m.recipe_title}</Link> — {m.author_name}</li>
              ))}
            </ul>
          </section>
        )}

        {licences.length > 0 && (
          <section className="credits-stats" aria-label="Répartition par licence">
            {licences.map(([lic, n]) => (
              <span key={lic} className={`credits-badge credits-badge--${licenseTone(lic)}`}>
                {lic} <span className="credits-badge-n">{n}</span>
              </span>
            ))}
          </section>
        )}

        {error && (
          <div className="credits-empty">
            <span className="credits-empty-icon">⚠️</span>
            <p className="credits-empty-title">Crédits indisponibles</p>
            <p className="credits-empty-sub">
              Le fichier des crédits n'a pas pu être chargé ({error}).
            </p>
          </div>
        )}

        {!error && credits === null && (
          <p className="credits-loading">Chargement des crédits…</p>
        )}

        {!error && credits !== null && filtered.length === 0 && (
          <div className="credits-empty">
            <span className="credits-empty-icon">🔍</span>
            <p className="credits-empty-title">
              {q ? `Aucun résultat pour « ${query} »` : 'Aucune photo créditée'}
            </p>
            {q && (
              <button className="credits-empty-reset" onClick={() => setQuery('')}>
                Réinitialiser la recherche
              </button>
            )}
          </div>
        )}

        {filtered.length > 0 && (
          <ul className="credits-list">
            {filtered.map(e => {
              const url = licenseUrl(e.license);
              return (
                <li key={e.slug} className="credits-item">
                  <img
                    className="credits-thumb"
                    src={`/images/recipes/${e.slug}.jpg`}
                    alt=""
                    loading="lazy"
                    width="64"
                    height="48"
                  />
                  <div className="credits-item-main">
                    <p className="credits-item-recipe">{e.recipe || e.slug}</p>
                    <p className="credits-item-meta">
                      <span className="credits-item-author">{e.author || 'auteur inconnu'}</span>
                      {e.source && <> · {e.source}</>}
                    </p>
                  </div>
                  <div className="credits-item-right">
                    {url ? (
                      <a
                        className={`credits-badge credits-badge--${licenseTone(e.license)}`}
                        href={url}
                        target="_blank"
                        rel="noreferrer license"
                      >{e.license}</a>
                    ) : (
                      <span className={`credits-badge credits-badge--${licenseTone(e.license)}`}>
                        {e.license || 'licence inconnue'}
                      </span>
                    )}
                    {e.page && (
                      <a
                        className="credits-item-src"
                        href={e.page}
                        target="_blank"
                        rel="noreferrer"
                      >Voir la photo d'origine ↗</a>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}

        <section className="credits-note credits-sources" aria-labelledby="credits-sources">
          <h2 id="credits-sources" className="credits-note-title">Sources des données</h2>
          <p>
            Les valeurs nutritionnelles, l'empreinte carbone et les prix affichés sont calculés à partir
            de bases publiques. VEGALIM les combine et les adapte à chaque recette : les résultats sont des
            estimations, sans engagement de ces organismes.
          </p>
          <ul className="credits-sources-list">
            {DATA_SOURCES.map(s => (
              <li key={s.name}>
                <a href={s.url} target="_blank" rel="noreferrer"><strong>{s.name}</strong></a>
                {' — '}{s.use}{' '}
                Licence : <a href={s.licenseUrl} target="_blank" rel="noreferrer license">{s.license}</a>.
                {s.note && <> {s.note}</>}
              </li>
            ))}
          </ul>
        </section>

        <div className="credits-back">
          <button className="credits-back-btn" onClick={() => navigate('/')}>
            ← Retour aux recettes
          </button>
        </div>
      </div>
    </div>
  );
}
