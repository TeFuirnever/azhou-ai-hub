# Site artwork

## Repository README hero

`og-hero-turbo-4k.png` (3872×2160) is the repository README hero, generated locally with the [Qwen-Image-2.1-Turbo](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo) checkpoint through the mflux 4-pass pipeline (Turbo 8-step first pass → Lanczos 1.5× → 0.33-strength img2img second pass → SeedVR2 upscale to 4K). It depicts the fox engineer orchestrating the hub's glowing skill cards.

## Hero and social preview

Active landing-page derivatives of [the workspace illustration](../azhou/wallpaper-scene-q-v3.png): `workspace-1672.webp` and `workspace-836.webp` serve responsive `<picture>` sources, `workspace-1672.jpg` (1672×941) serves the JPEG fallback, and `og-workspace.jpg` (1200×630) serves `og:image` and `twitter:image`. Their terms follow the [Azhou artwork notice](../azhou/NOTICE.md).

Regenerate workspace WebPs from the repository root with Python 3 and Pillow:

```sh
python3 - <<'EOF'
from PIL import Image
src = Image.open("assets/azhou/wallpaper-scene-q-v3.png")
src.save("assets/site/workspace-1672.webp", format="WEBP", quality=82, method=6)
src.resize((836, round(src.height * 836 / src.width)), Image.Resampling.LANCZOS).save(
    "assets/site/workspace-836.webp", format="WEBP", quality=82, method=6
)
EOF
```

Regenerate the fallback and social preview JPEGs on macOS with `sips`:

```sh
sips -s format jpeg -s formatOptions 80 assets/azhou/wallpaper-scene-q-v3.png --out assets/site/workspace-1672.jpg
sips --resampleWidth 1200 -s format jpeg -s formatOptions 85 assets/azhou/wallpaper-scene-q-v3.png --out /tmp/og_tmp.jpg
sips --cropToHeightWidth 630 1200 /tmp/og_tmp.jpg --out assets/site/og-workspace.jpg
rm -f /tmp/og_tmp.jpg
```

## Avatar and icons

The official site uses two resizes of the [Azhou Bot entry portrait](../azhou/entry-avatar.png) with the maintainer's permission. `azhou-avatar.png` (64×64) supplies the navigation, Ask Azhou install heading, and favicon. `apple-touch-icon.png` (180×180) supplies the Home Screen icon.

Azhou artwork © 小亮 (阿舟 / Azhou), CC BY-NC-ND 4.0. See the [Azhou artwork notice](../azhou/NOTICE.md).

Regenerate the PNGs from the repository root with Python 3 and Pillow 13.0.0 with zlib-ng 2.3.3:

```sh
python3 - <<'EOF'
from PIL import Image

with Image.open("assets/azhou/entry-avatar.png") as source:
    for name, size in (("azhou-avatar", 64), ("apple-touch-icon", 180)):
        source.resize((size, size), Image.Resampling.LANCZOS).save(
            f"assets/site/{name}.png", format="PNG", compress_level=9
        )
EOF
```
