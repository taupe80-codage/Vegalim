/**
 * photoLicense.js — Liens et couleurs des licences des photos.
 *
 * Partagé par la page Crédits et le crédit affiché sous la photo de chaque
 * recette : les licences Creative Commons demandent de citer l'auteur, la
 * licence (avec un lien vers son texte) et la source.
 */

/** Lien vers le texte de la licence, pour que le lecteur puisse la vérifier. */
export function licenseUrl(license) {
  const l = (license || '').trim().toLowerCase();
  if (!l) return null;
  if (l.startsWith('cc0')) return 'https://creativecommons.org/publicdomain/zero/1.0/';
  if (l.includes('public domain') || l.startsWith('cc pdm')) {
    return 'https://creativecommons.org/publicdomain/mark/1.0/';
  }
  const m = l.match(/^cc\s+(by(?:-sa|-nc|-nd)*)\s+([\d.]+)/);
  return m ? `https://creativecommons.org/licenses/${m[1]}/${m[2]}/` : null;
}

/** Couleur du badge : domaine public en bleu, partage à l'identique en ambre. */
export function licenseTone(license) {
  const l = (license || '').toLowerCase();
  if (l.startsWith('cc0') || l.includes('public domain') || l.startsWith('cc pdm')) return 'pd';
  if (l.includes('-sa')) return 'sa';
  return 'by';
}
