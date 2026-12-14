"""Cover image optimisation for blog posts.

Every post's cover is stored as one JPEG plus WebP variants:

    <slug>-cover.jpg            at most MAX_W wide — the <img src>, og:image
    <slug>-cover-<width>.webp   one per entry in plan()["widths"] — the srcset

The JPEG stays the canonical file because some social-media crawlers still
cannot read WebP. Variant file names carry their real pixel width, so the
srcset can be rebuilt from a directory listing alone (see existing()).

Photos inside an article work the same way, under a "-bild-" name:

    <slug>-bild-<nr>.jpg  +  <slug>-bild-<nr>-<width>.webp

They are created from the command line and then referenced in the manuscript
as ![caption](/assets/blog/<slug>-bild-<nr>.jpg):

    python3 scripts/cover_images.py <slug> photo1.jpg photo2.jpg …
"""
import glob
import os
import re
import sys

MAX_W = 1600
SMALL_W = 800
BODY_MAX_W = 1400            # the text column is ~700px wide, so this is 2x
JPEG_QUALITY = 82
WEBP_QUALITY = 80


class CoverError(Exception):
    pass


def _pil():
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise CoverError(
            "Das Paket 'Pillow' fehlt. Bitte die Publish-App neu starten "
            "(sie installiert es selbst) oder 'pip install Pillow' ausführen.")
    return Image, ImageOps


def _open(src):
    Image, ImageOps = _pil()
    try:
        im = Image.open(src)
        im.load()
    except Exception as e:                      # noqa: BLE001 — PIL raises many types
        raise CoverError(f"Titelbild konnte nicht gelesen werden: {e}")
    # Phone photos are often stored sideways with an EXIF rotation flag.
    return ImageOps.exif_transpose(im)


def _widths(width):
    return sorted({min(SMALL_W, width), width})


def _plan_for(im, max_w=MAX_W):
    w, h = im.size
    if w > max_w:
        w, h = max_w, round(h * max_w / w)
    return {"width": w, "height": h, "widths": _widths(w)}


def plan(src):
    """Size of the JPEG and widths of the WebP variants write_set() would
    produce for src — without writing anything (used by previews)."""
    return _plan_for(_open(src))


def _variant_re(slug):
    return re.compile(re.escape(slug) + r"-cover-(\d+)\.webp$")


def all_files(slug, img_dir):
    """Every cover file that belongs to exactly this slug ('p', not 'p-de')."""
    files = glob.glob(os.path.join(img_dir, f"{slug}-cover.*"))
    rx = _variant_re(slug)
    files += [p for p in glob.glob(os.path.join(img_dir, f"{slug}-cover-*.webp"))
              if rx.match(os.path.basename(p))]
    return sorted(files)


def write_set(src, slug, img_dir):
    """Write the JPEG + WebP set for slug from src and remove any other cover
    file of that slug (an old .png, variants of a previous, wider cover).
    src may be the slug's own current cover. Returns the paths written."""
    stale = all_files(slug, img_dir)
    written = _write(src, os.path.join(img_dir, f"{slug}-cover"), MAX_W)
    for path in stale:
        if path not in written:
            os.remove(path)
    return written


def _write(src, base, max_w):
    """Write <base>.jpg and its <base>-<width>.webp variants; return the paths."""
    Image, _ = _pil()
    im = _open(src)
    if im.mode in ("RGBA", "LA", "P"):
        # JPEG has no alpha channel; without this transparent areas turn black.
        rgba = im.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.split()[-1])
        im = flat
    else:
        im = im.convert("RGB")

    p = _plan_for(im, max_w)
    if im.size[0] != p["width"]:
        im = im.resize((p["width"], p["height"]), Image.LANCZOS)

    written = []
    jpg = f"{base}.jpg"
    # No exif= argument: metadata (GPS position, camera model) is dropped.
    im.save(jpg, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    written.append(jpg)
    for width in p["widths"]:
        variant = im if width == p["width"] else im.resize(
            (width, round(p["height"] * width / p["width"])), Image.LANCZOS)
        path = f"{base}-{width}.webp"
        variant.save(path, "WEBP", quality=WEBP_QUALITY, method=6)
        written.append(path)
    return written


def write_body_image(src, slug, number, img_dir):
    """Write the JPEG + WebP set for photo `number` of slug's article."""
    return _write(src, os.path.join(img_dir, f"{slug}-bild-{number:02d}"), BODY_MAX_W)


def body_files(slug, img_dir):
    """Every article photo (not the cover) that belongs to exactly this slug."""
    rx = re.compile(re.escape(slug) + r"-bild-\d+(-\d+)?\.(jpg|webp)$")
    return sorted(p for p in glob.glob(os.path.join(img_dir, f"{slug}-bild-*"))
                  if rx.match(os.path.basename(p)))


def body_image(jpg):
    """Size, WebP widths and files of an article photo on disk."""
    if not os.path.exists(jpg):
        raise CoverError(f"Bild im Text nicht gefunden: {os.path.basename(jpg)}")
    base = os.path.splitext(jpg)[0]
    rx = re.compile(re.escape(os.path.basename(base)) + r"-(\d+)\.webp$")
    matches = (rx.match(os.path.basename(p)) for p in glob.glob(f"{base}-*.webp"))
    widths = sorted(int(m.group(1)) for m in matches if m)
    Image, _ = _pil()
    with Image.open(jpg) as im:
        w, h = im.size
    return {"width": w, "height": h, "widths": widths,
            "files": [jpg] + [f"{base}-{x}.webp" for x in widths]}


def existing(slug, img_dir):
    """The optimised set already on disk for slug, or None when there is no
    <slug>-cover.jpg with at least one WebP variant next to it."""
    jpg = os.path.join(img_dir, f"{slug}-cover.jpg")
    rx = _variant_re(slug)
    widths = sorted(int(rx.match(os.path.basename(p)).group(1))
                    for p in all_files(slug, img_dir)
                    if rx.match(os.path.basename(p)))
    if not os.path.exists(jpg) or not widths:
        return None
    Image, _ = _pil()
    with Image.open(jpg) as im:
        w, h = im.size
    return {"width": w, "height": h, "widths": widths,
            "files": [jpg] + [os.path.join(img_dir, f"{slug}-cover-{x}.webp")
                              for x in widths]}


def img_attrs(slug, widths, sizes):
    """The srcset/sizes attributes for an <img> showing slug's cover."""
    srcset = ", ".join(f"/assets/blog/{slug}-cover-{w}.webp {w}w" for w in widths)
    return f' srcset="{srcset}" sizes="{sizes}"'


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: cover_images.py SLUG PHOTO [PHOTO …]")
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "assets", "blog")
    for nr, photo in enumerate(sys.argv[2:], 1):
        jpg_path = write_body_image(photo, sys.argv[1], nr, out_dir)[0]
        print(f"![](/assets/blog/{os.path.basename(jpg_path)})  ← {os.path.basename(photo)}")
