/**
 * healthStore — données de santé gardées dans le navigateur (phase du cycle,
 * date de début du cycle, ménopause).
 *
 * Elles ne sont jamais enregistrées sur le serveur : seule la phase choisie lui
 * est envoyée, dans le corps d'une requête POST (api.js, cycle), pour calculer
 * les recettes adaptées, puis oubliée. Par défaut elles vivent dans
 * sessionStorage et disparaissent à la fermeture de l'onglet ; elles ne restent
 * dans localStorage que si la personne coche « Mémoriser sur cet appareil »
 * (page Mon profil). clearAll() efface tout.
 */

export const HEALTH_KEYS = {
  cyclePhase: 'alim_cycle_phase',
  cycleStart: 'alim_cycle_start',
  menopause:  'alim_menopause',
};
const REMEMBER_KEY = 'alim_health_remember';
const ALL = Object.values(HEALTH_KEYS);

function safe(fn, fallback) {
  try { return fn(); } catch { return fallback; }
}

export function isRemembered() {
  return safe(() => localStorage.getItem(REMEMBER_KEY) === 'true', false);
}

// Avant ce module, ces valeurs restaient dans localStorage sans que la personne
// l'ait choisi : sans choix explicite, on les déplace en stockage de session.
function migrateOnce() {
  if (isRemembered()) return;
  safe(() => {
    for (const k of ALL) {
      const v = localStorage.getItem(k);
      if (v !== null) {
        if (sessionStorage.getItem(k) === null) sessionStorage.setItem(k, v);
        localStorage.removeItem(k);
      }
    }
  });
}
migrateOnce();

const store = () => (isRemembered() ? localStorage : sessionStorage);
const other = () => (isRemembered() ? sessionStorage : localStorage);

export function getHealth(key) {
  return safe(() => store().getItem(key), null);
}

export function setHealth(key, value) {
  safe(() => {
    store().setItem(key, value);
    other().removeItem(key);
  });
}

export function removeHealth(key) {
  safe(() => { localStorage.removeItem(key); sessionStorage.removeItem(key); });
}

/** Choisit où vivent les données : true = cet appareil, false = cette session. */
export function setRemembered(remember) {
  safe(() => {
    const from = remember ? sessionStorage : localStorage;
    const to   = remember ? localStorage : sessionStorage;
    for (const k of ALL) {
      const v = from.getItem(k);
      if (v !== null) { to.setItem(k, v); from.removeItem(k); }
    }
    if (remember) localStorage.setItem(REMEMBER_KEY, 'true');
    else localStorage.removeItem(REMEMBER_KEY);
  });
}

export function clearAll() {
  for (const k of ALL) removeHealth(k);
  safe(() => localStorage.removeItem(REMEMBER_KEY));
}
