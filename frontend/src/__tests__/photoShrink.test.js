import { afterEach, describe, expect, it, vi } from 'vitest';
import { fitWithin, shrinkPhoto, PHOTO_MAX_SIDE } from '../photoShrink';

describe('fitWithin', () => {
  it('garde les proportions dans 1600 × 1600', () => {
    expect(fitWithin(4000, 3000)).toEqual({ width: 1600, height: 1200 });
    expect(fitWithin(3000, 4000)).toEqual({ width: 1200, height: 1600 });
    expect(fitWithin(8000, 2000)).toEqual({ width: 1600, height: 400 });
  });
  it('ne grossit jamais une petite photo', () => {
    expect(fitWithin(1200, 900)).toEqual({ width: 1200, height: 900 });
    expect(fitWithin(1600, 1600)).toEqual({ width: 1600, height: 1600 });
  });
  it('même plafond que le serveur', () => {
    expect(PHOTO_MAX_SIDE).toBe(1600);
  });
});

describe('shrinkPhoto', () => {
  afterEach(() => vi.unstubAllGlobals());

  const fakeBrowser = ({ width, height, fail = false }) => {
    const ctx = { fillRect: vi.fn(), drawImage: vi.fn(), fillStyle: '' };
    const canvas = {
      width: 0, height: 0,
      getContext: () => ctx,
      toBlob: (cb, type) => cb(new Blob(['jpeg'], { type })),
    };
    const bitmap = { width, height, close: vi.fn() };
    vi.stubGlobal('createImageBitmap', fail
      ? vi.fn().mockRejectedValue(new Error('format inconnu'))
      : vi.fn().mockResolvedValue(bitmap));
    vi.stubGlobal('document', { createElement: () => canvas });
    return { ctx, canvas, bitmap };
  };

  it('réduit une grande photo en JPEG de 1600 px, sur fond blanc', async () => {
    const { ctx, canvas, bitmap } = fakeBrowser({ width: 4000, height: 3000 });
    const big = new File([new Uint8Array(10)], 'IMG_0001.HEIC', { type: 'image/heic' });
    const out = await shrinkPhoto(big);
    expect(out).not.toBe(big);
    expect(out.type).toBe('image/jpeg');
    expect(out.name).toBe('IMG_0001.jpg');
    expect([canvas.width, canvas.height]).toEqual([1600, 1200]);
    expect(ctx.fillStyle).toBe('#ffffff');
    expect(ctx.drawImage).toHaveBeenCalledWith(bitmap, 0, 0, 1600, 1200);
    expect(bitmap.close).toHaveBeenCalled();
  });

  it('laisse partir telle quelle une petite photo JPEG', async () => {
    fakeBrowser({ width: 1200, height: 900 });
    const small = new File([new Uint8Array(10)], 'plat.jpg', { type: 'image/jpeg' });
    expect(await shrinkPhoto(small)).toBe(small);
  });

  it('renvoie la photo d\'origine si le navigateur ne sait pas la lire', async () => {
    fakeBrowser({ width: 0, height: 0, fail: true });
    const f = new File([new Uint8Array(10)], 'x.jpg', { type: 'image/jpeg' });
    expect(await shrinkPhoto(f)).toBe(f);
  });

  it('sans les API du navigateur (tests, vieux navigateurs) : photo d\'origine', async () => {
    const f = new File([new Uint8Array(10)], 'x.jpg', { type: 'image/jpeg' });
    expect(await shrinkPhoto(f)).toBe(f);
  });
});
