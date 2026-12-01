"""
tests/test_photos_memoire.py — Une photo envoyée ne doit pas faire tomber le serveur.

Mesures du 2026-11-27 (Linux) : une photo JPEG de 40 Mpx coûtait 309 Mo de
mémoire pour 256 Mo disponibles chez l'hébergeur ; une WebP de 12 Mpx, 195 Mo.
Désormais : JPEG décodé à l'échelle utile (draft), PNG/WebP plafonnés, une
seule photo traitée à la fois.
"""
from __future__ import annotations

import io
import threading
import time

import pytest
from PIL import Image

from backend.services import contribution_service as cs


@pytest.fixture(autouse=True)
def _dossier_photos(tmp_path, monkeypatch):
    monkeypatch.setattr(cs, "PHOTO_DIR", tmp_path / "photos")


def _image(fmt: str, w: int, h: int) -> bytes:
    img = Image.effect_noise((max(1, w // 8), max(1, h // 8)), 40).convert("RGB").resize((w, h))
    buf = io.BytesIO()
    img.save(buf, fmt, **({"quality": 80} if fmt in ("JPEG", "WEBP") else {}))
    return buf.getvalue()


def _espionner_draft(monkeypatch) -> list:
    """Appels de JpegImageFile.draft faits par save_photo (mode « RGB ») et
    taille réellement décodée ensuite."""
    from PIL import JpegImagePlugin
    appels = []
    vrai = JpegImagePlugin.JpegImageFile.draft

    def espion(self, mode, size):
        res = vrai(self, mode, size)
        if mode == "RGB":
            appels.append((size, self.size))
        return res

    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "draft", espion)
    return appels


def test_grand_jpeg_accepte_et_decode_a_echelle_reduite(monkeypatch):
    appels = _espionner_draft(monkeypatch)
    token = cs.save_photo(_image("JPEG", 4000, 3000))           # 12 Mpx
    with Image.open(cs.photo_path(token)) as out:
        assert max(out.size) == 1600 and out.format == "JPEG"
    # demandé à la taille utile, décodé au 1/2 (2000 × 1500) et non en 4000 × 3000
    assert appels == [((1600, 1200), (2000, 1500))]


def test_petit_jpeg_sans_decodage_reduit(monkeypatch):
    appels = _espionner_draft(monkeypatch)
    cs.save_photo(_image("JPEG", 1200, 900))
    assert appels == []


@pytest.mark.parametrize("fmt, w, h, libelle", [
    ("JPEG", 4800, 3600, "16 mégapixels au plus en JPEG"),       # 17,3 Mpx
    ("PNG", 2600, 2000, "5 mégapixels au plus en PNG"),          # 5,2 Mpx
    ("WEBP", 1800, 1200, "2,1 mégapixels au plus en WebP"),      # 2,16 Mpx
])
def test_photos_trop_grandes_refusees_avec_un_message_utile(fmt, w, h, libelle):
    with pytest.raises(ValueError, match=libelle) as err:
        cs.save_photo(_image(fmt, w, h))
    assert "Réduisez-la" in str(err.value)


@pytest.mark.parametrize("fmt, w, h", [("PNG", 2400, 2000), ("WEBP", 1920, 1080)])
def test_png_et_webp_sous_le_plafond_acceptes(fmt, w, h):
    token = cs.save_photo(_image(fmt, w, h))
    with Image.open(cs.photo_path(token)) as out:
        assert max(out.size) <= 1600 and out.format == "JPEG"


def test_une_seule_photo_traitee_a_la_fois(monkeypatch):
    from PIL import ImageOps
    en_cours, maxi, verrou = [0], [0], threading.Lock()
    vrai = ImageOps.exif_transpose

    def lent(img):
        with verrou:
            en_cours[0] += 1
            maxi[0] = max(maxi[0], en_cours[0])
        time.sleep(0.05)
        with verrou:
            en_cours[0] -= 1
        return vrai(img)

    monkeypatch.setattr(ImageOps, "exif_transpose", lent)
    raw = _image("JPEG", 800, 600)
    fils = [threading.Thread(target=cs.save_photo, args=(raw,)) for _ in range(4)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert maxi[0] == 1
