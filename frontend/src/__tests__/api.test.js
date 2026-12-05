import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

function stubLocalStorage(initial = {}) {
  const store = { ...initial };
  vi.stubGlobal('localStorage', {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: (k) => { delete store[k]; },
  });
  return store;
}

describe('api.js', () => {
  beforeEach(() => { vi.resetModules(); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it('envoie le jeton JWT quand il est présent', async () => {
    stubLocalStorage({ alim_token: 'abc' });
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ ok: 1 }) });
    vi.stubGlobal('fetch', fetchMock);
    const { auth } = await import('../api');
    await auth.me();
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe('Bearer abc');
  });

  it("remonte le « detail » de l'API en message d'erreur", async () => {
    stubLocalStorage();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status: 401, json: async () => ({ detail: 'Authentification requise' }),
    }));
    const { planning } = await import('../api');
    await expect(planning.updatePrice('olive_oil', '1L', 5)).rejects.toThrow('Authentification requise');
  });

  it('garde « Erreur <status> » si le corps n’est pas du JSON', async () => {
    stubLocalStorage();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status: 502, json: async () => { throw new SyntaxError('html'); },
    }));
    const { auth } = await import('../api');
    await expect(auth.me()).rejects.toThrow('Erreur 502');
  });

  it('setToken(null) supprime le jeton', async () => {
    const store = stubLocalStorage({ alim_token: 'abc' });
    const { setToken, getToken } = await import('../api');
    setToken(null);
    expect(getToken()).toBeNull();
    expect(store.alim_token).toBeUndefined();
  });
});

describe('errorMessage — erreurs de validation (422)', () => {
  it('traduit une liste FastAPI au lieu d’afficher [object Object]', async () => {
    const { errorMessage } = await import('../api');
    expect(errorMessage([{ type: 'value_error', loc: ['body', 'email'], msg: 'value is not a valid email address' }], 422))
      .toBe('Adresse e-mail invalide.');
    expect(errorMessage([{ type: 'value_error', loc: ['body', 'password'], msg: 'Value error, Mot de passe trop court — minimum 8 caractères' }], 422))
      .toBe('Mot de passe trop court — minimum 8 caractères');
    expect(errorMessage([{ type: 'string_too_short', loc: ['body', 'name'], msg: 'String should have at least 1 character' }], 422))
      .toBe('Prénom : valeur refusée.');
    expect(errorMessage([{ type: 'missing', loc: ['body', 'x'] }], 422))
      .toBe('Données refusées : vérifiez les champs du formulaire.');
  });

  it('garde un texte tel quel, et « Erreur <status> » sans détail', async () => {
    const { errorMessage } = await import('../api');
    expect(errorMessage('Email ou mot de passe incorrect', 401)).toBe('Email ou mot de passe incorrect');
    expect(errorMessage(undefined, 500)).toBe('Erreur 500');
  });

  it('request() lève le message traduit', async () => {
    stubLocalStorage();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status: 422,
      json: async () => ({ detail: [{ type: 'value_error', loc: ['body', 'email'], msg: 'bad' }] }),
    }));
    const { auth } = await import('../api');
    await expect(auth.forgotPassword('x@y')).rejects.toThrow('Adresse e-mail invalide.');
    vi.unstubAllGlobals();
  });
});
