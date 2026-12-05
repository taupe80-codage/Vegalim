/**
 * homeSearchUrl.js — Recherche texte de l'accueil dans l'adresse (#/?q=lentilles).
 *
 * Une recherche lancée s'inscrit dans l'adresse : le lien se partage, et le
 * retour arrière du navigateur depuis une fiche retrouve les mêmes résultats.
 * Les autres paramètres du hash (jetons d'e-mail…) sont conservés.
 */

/** Texte recherché dans un hash (« #/?q=soupe » → « soupe »). */
export function queryFromHash(hash) {
  try {
    return (new URLSearchParams(String(hash || '').split('?')[1] || '').get('q') || '').trim();
  } catch {
    return '';
  }
}

/** Hash avec q remplacé (ou retiré si vide), même chemin et autres paramètres. */
export function hashWithQuery(hash, q) {
  const [path, qs] = String(hash || '').replace(/^#/, '').split('?');
  const sp = new URLSearchParams(qs || '');
  const text = (q || '').trim();
  if (text) sp.set('q', text); else sp.delete('q');
  const s = sp.toString();
  return `#${path || '/'}${s ? `?${s}` : ''}`;
}
