/**
 * photoShrink.js — Réduit une photo dans le navigateur avant l'envoi.
 *
 * Le serveur garde de toute façon 1600 px au plus (contribution_service.save_photo) :
 * envoyer la photo déjà réduite évite de lui faire décoder 12 à 48 mégapixels
 * (jusqu'à 300 Mo de mémoire pour une seule photo, sur un hébergement de
 * 256 Mo — mesuré le 2026-11-27) et accélère l'envoi depuis un téléphone.
 *
 * Le recadrage EXIF (photo prise en portrait) est appliqué par le navigateur ;
 * la photo ré-encodée ne garde aucune métadonnée (ni GPS ni appareil).
 * Si le navigateur ne sait pas faire (format inconnu, API absente), la photo
 * part telle quelle : le serveur la vérifie et la réduit lui-même.
 */

export const PHOTO_MAX_SIDE = 1600;          // même valeur que save_photo(max_side)
const JPEG_QUALITY = 0.9;                     // le serveur ré-encode ensuite à 85
const ALREADY_SMALL_BYTES = 1.5 * 1024 * 1024;

/** Dimensions qui tiennent dans max × max en gardant les proportions. */
export function fitWithin(width, height, max = PHOTO_MAX_SIDE) {
  if (!(width > 0 && height > 0)) return { width: 0, height: 0 };
  if (width <= max && height <= max) return { width, height };
  const ratio = max / Math.max(width, height);
  return { width: Math.max(1, Math.round(width * ratio)), height: Math.max(1, Math.round(height * ratio)) };
}

function canShrink() {
  return typeof createImageBitmap === 'function'
    && typeof document !== 'undefined'
    && typeof document.createElement('canvas').getContext === 'function';
}

/**
 * Renvoie un File JPEG d'au plus max px de côté, ou le fichier d'origine si la
 * réduction est inutile (déjà petit JPEG) ou impossible.
 */
export async function shrinkPhoto(file, max = PHOTO_MAX_SIDE) {
  if (!file || !canShrink()) return file;
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const { width, height } = fitWithin(bitmap.width, bitmap.height, max);
    const unchanged = width === bitmap.width && height === bitmap.height;
    if (unchanged && file.type === 'image/jpeg' && file.size <= ALREADY_SMALL_BYTES) return file;

    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (!ctx) return file;
    ctx.fillStyle = '#ffffff';                // PNG transparent : fond blanc plutôt que noir
    ctx.fillRect(0, 0, width, height);
    ctx.drawImage(bitmap, 0, 0, width, height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY));
    if (!blob) return file;
    const name = (file.name || 'photo').replace(/\.[^.]+$/, '') + '.jpg';
    return new File([blob], name, { type: 'image/jpeg', lastModified: Date.now() });
  } catch {
    return file;                              // format non décodable ici (HEIC…) : le serveur tranchera
  } finally {
    bitmap?.close?.();
  }
}
