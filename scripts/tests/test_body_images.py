import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cover_images
import html_to_md
import publish_post

BODY = """Erster Absatz.

![Links „A“ (Mitte). Foto: X](/assets/blog/post-bild-01.jpg)

Zweiter Absatz.

![Eins](/assets/blog/post-bild-01.jpg)
![Zwei](/assets/blog/post-bild-02.jpg)

Dritter Absatz."""


@pytest.fixture
def photos(tmp_path, monkeypatch):
    from PIL import Image
    img_dir = tmp_path / "assets" / "blog"
    img_dir.mkdir(parents=True)
    for nr, size in enumerate([(1920, 1280), (1280, 1920)], 1):
        src = tmp_path / f"{nr}.jpg"
        Image.new("RGB", size, (20, 60, 120)).save(src)
        cover_images.write_body_image(str(src), "post", nr, str(img_dir))
    monkeypatch.setattr(publish_post, "ROOT", str(tmp_path))
    return img_dir


def test_single_photo_and_gallery(photos):
    html = publish_post.md_to_blocks(BODY, "de")
    assert html.count("<img ") == 3
    assert html.count('class="article-gallery"') == 1
    assert "post-bild-01-800.webp 800w, /assets/blog/post-bild-01-1400.webp 1400w" in html
    assert 'width="1400" height="933"' in html
    assert "article-figure is-portrait" in html


def test_markdown_survives_the_rich_text_round_trip(photos):
    html = publish_post.md_to_blocks(BODY, "de")
    assert html_to_md.fragment_to_md(html) == BODY


def test_fidelity_counts_caption_but_not_path():
    assert publish_post.words("![Ein Bild](/assets/blog/post-bild-01.jpg)") == ["ein", "bild"]


def test_missing_photo_is_refused(photos):
    with pytest.raises(publish_post.PublishError):
        publish_post.md_to_blocks("![X](/assets/blog/post-bild-09.jpg)", "de")


def test_body_files_match_only_this_slug(photos):
    (photos / "post-bild-tr-cover.jpg").write_bytes(b"")
    names = [os.path.basename(p) for p in cover_images.body_files("post", str(photos))]
    assert len(names) == 6 and "post-bild-tr-cover.jpg" not in names
