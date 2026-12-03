import { describe, it, expect, beforeEach, vi } from 'vitest';

// Le module migre localStorage au chargement : on le recharge pour chaque test.
async function load() {
  vi.resetModules();
  return import('../healthStore');
}

// Environnement « node » : pas de Web Storage, on en fournit un en mémoire.
function memoryStorage() {
  const m = new Map();
  return {
    getItem: k => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => { m.set(k, String(v)); },
    removeItem: k => { m.delete(k); },
    clear: () => m.clear(),
  };
}

describe('healthStore', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage());
    vi.stubGlobal('sessionStorage', memoryStorage());
  });

  it('garde les données en session par défaut', async () => {
    const h = await load();
    h.setHealth(h.HEALTH_KEYS.cyclePhase, 'luteal');
    expect(sessionStorage.getItem('alim_cycle_phase')).toBe('luteal');
    expect(localStorage.getItem('alim_cycle_phase')).toBeNull();
    expect(h.getHealth(h.HEALTH_KEYS.cyclePhase)).toBe('luteal');
  });

  it('déplace en session les anciennes valeurs de localStorage', async () => {
    localStorage.setItem('alim_menopause', 'true');
    const h = await load();
    expect(localStorage.getItem('alim_menopause')).toBeNull();
    expect(h.getHealth(h.HEALTH_KEYS.menopause)).toBe('true');
  });

  it('mémorise sur l\'appareil seulement sur demande, et efface tout', async () => {
    const h = await load();
    h.setHealth(h.HEALTH_KEYS.cycleStart, '2026-12-01');
    h.setRemembered(true);
    expect(localStorage.getItem('alim_cycle_start')).toBe('2026-12-01');
    expect(sessionStorage.getItem('alim_cycle_start')).toBeNull();
    const again = await load();   // rechargement : la valeur mémorisée reste
    expect(again.getHealth(again.HEALTH_KEYS.cycleStart)).toBe('2026-12-01');
    again.clearAll();
    expect(localStorage.getItem('alim_cycle_start')).toBeNull();
    expect(again.isRemembered()).toBe(false);
  });
});
