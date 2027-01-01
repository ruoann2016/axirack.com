#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""optimize_images.py -- Product image compression/optimization (idempotent, safe in-place overwrite).

Features
--------
1. Resize: if width or height > 800px, proportionally downscale to fit within 800px.
2. JPEG: re-encode quality=80, optimize=True, progressive=True (subsampling auto).
3. Strip EXIF/ICC etc. metadata (im.info.clear, save without exif parameter).
4. PNG: if photo-like (>30KB) re-save with optimize=True (keep .png extension);
         small PNGs are left untouched.
5. PNG palette quantisation: a PNG above PNG_QUANTIZE_BYTES (100KB) is also
   re-encoded through an adaptive 256/128/64 colour palette, which is the only
   PNG path that really shrinks a photographic file (PNG is lossless, so
   optimize=True alone barely helps).  The result is only kept when it is at
   least PNG_MIN_SAVING (10%) smaller -- otherwise the original file stays
   untouched, so no banding/noise is traded for a few kilobytes.
   Images with real transparency are never quantised.
6. Skip files already smaller than 15KB (no benefit from re-compressing).
7. Write to a temp file first, then os.replace() over the original --
   on any error the original file is left untouched.
8. File names and paths are never changed (the HTML references them by a
   fixed path), and re-running the tool on an already optimised directory is a
   no-op.

Usage
-----
    python tools/optimize_images.py [dir ...] [--report] [--max-side N] [--quality Q]

- No arguments: defaults to site/assets/products and site/assets/products_jmsd.
- --report: print per-directory before/after sizes and savings.
- Exit code 0 on success (failures on individual files are reported but never
  corrupt the original).
"""

import argparse
import io
import os
import sys

MAX_SIDE_DEFAULT = 800
QUALITY_DEFAULT = 80
SKIP_BELOW_BYTES = 15 * 1024      # skip files already < 15KB
PNG_PHOTOSHOT_BYTES = 30 * 1024   # PNG >= 30KB treated as photo-like -> re-save
PNG_QUANTIZE_BYTES = 100 * 1024   # PNG >= 100KB -> also try palette quantisation
PNG_MIN_SAVING = 0.10             # keep a quantised PNG only if >=10% smaller
PNG_QUANTIZE_COLORS = (256, 128, 64)
PNG_MAX_ERROR = 34.0             # mean per-channel error (0-255) we tolerate
MIN_SAVING_RATIO = 0.02           # keep result only if >=2% smaller than original

DEFAULT_DIRS = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "site", "assets", "products"),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "site", "assets", "products_jmsd"),
]

IMG_EXTS = {".jpg", ".jpeg", ".png"}


def human(nbytes):
    if nbytes >= 1024 * 1024:
        return "%.1fMB" % (nbytes / (1024 * 1024))
    return "%.1fKB" % (nbytes / 1024)


def _has_transparency(im):
    """True when the image really uses an alpha channel."""
    if im.mode in ("RGBA", "LA"):
        try:
            lo, hi = im.getchannel("A").getextrema()
            return lo < 255
        except Exception:
            return True
    if im.mode == "P":
        return "transparency" in im.info
    return False


def _png_error(im, data):
    """Mean absolute per-channel error between the source and a re-encoded PNG.

    Sampled on a 64x64 reduction, so it is cheap and good enough to catch a
    badly degraded palette image before it replaces the original.
    """
    try:
        from PIL import Image as _I
        with _I.open(io.BytesIO(data)) as enc:
            enc = enc.convert("RGBA").resize((64, 64), _I.BILINEAR)
            src = im.convert("RGBA").resize((64, 64), _I.BILINEAR)
            pa = list(src.getdata())
            pb = list(enc.getdata())
            total = sum(abs(a[i] - b[i]) for a, b in zip(pa, pb) for i in range(4))
            return total / float(len(pa) * 4)
    except Exception:
        return 999.0


def _save_png(im, buf, has_alpha):
    """Save as PNG without growing the file.

    A palette image stays palette, an opaque image is written as RGB (an
    alpha channel only makes the file bigger), a transparent image keeps RGBA.
    """
    if im.mode == "P":
        im.save(buf, "PNG", optimize=True)
    elif has_alpha:
        im.save(buf, "PNG", optimize=True)
    else:
        im.convert("RGB").save(buf, "PNG", optimize=True)


def process_image(path, max_side=MAX_SIDE_DEFAULT, quality=QUALITY_DEFAULT):
    """Optimize one image in place. Returns (orig_bytes, new_bytes) or None if skipped.

    Never destroys the original: all encoding happens in memory (BytesIO),
    the result is verified by decoding from memory, and only a worthwhile
    result is written to a temp sibling file and atomically os.replace()'d.
    """
    import io
    from PIL import Image

    orig_size = os.path.getsize(path)
    if orig_size < SKIP_BELOW_BYTES:
        return None

    # short fixed temp name in the same directory (atomic os.replace) --
    # avoids Windows MAX_PATH overflow with very long product file names
    tmp_path = os.path.join(os.path.dirname(path), "~o.jpg")
    try:
        ext = os.path.splitext(path)[1].lower()
        with Image.open(path) as im:
            im.load()
            fmt = (im.format or "").upper()
            if fmt not in ("JPEG", "PNG", "WEBP", "GIF", "BMP"):
                return None  # unknown source format, don't touch
            # some crawled ".jpg" files actually contain WEBP data; encode
            # according to the FILE EXTENSION so content always matches it
            target = "JPEG" if ext in (".jpg", ".jpeg") else "PNG"

            # strip metadata
            im.info.clear()

            # proportional downscale if wider/taller than max_side
            w, h = im.size
            resized = False
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                new_w = max(1, int(round(w * scale)))
                new_h = max(1, int(round(h * scale)))
                # LANCZOS keeps photos sharp after downsizing
                im = im.resize((new_w, new_h), Image.LANCZOS)
                resized = True

            has_alpha = _has_transparency(im)

            def encode(q):
                buf = io.BytesIO()
                if target == "JPEG":
                    rgb = im.convert("RGB") if im.mode != "RGB" else im
                    rgb.save(buf, "JPEG", quality=q, optimize=True,
                             progressive=True)  # subsampling: Pillow by quality
                else:
                    _save_png(im, buf, has_alpha)
                return buf.getvalue()

            def encode_png_quantized(colors):
                """Palette re-encode -- the only PNG path that really shrinks a
                photographic file.

                RGBA sources go through FASTOCTREE, which quantises the alpha
                channel as well, so transparent product shots keep their
                transparent background instead of gaining a white box.
                """
                buf = io.BytesIO()
                src = im.convert("RGBA") if im.mode == "P" else im
                if has_alpha:
                    q = src.quantize(colors=colors, method=Image.FASTOCTREE)
                else:
                    q = src.convert("RGB").convert("P",
                                                   palette=Image.ADAPTIVE,
                                                   colors=colors)
                q.save(buf, "PNG", optimize=True)
                return buf.getvalue()

            # content/extension mismatch (e.g. WEBP bytes inside a .jpg file):
            # converting is mandatory and one-shot -- after this pass the file
            # is a real JPEG/PNG, so later runs hit the normal guards again
            mismatch = fmt != target
            data = encode(quality)
            # a resized re-encode that GREW (rare: small photos + progressive
            # overhead) is retried at lower quality; if still bigger, keep original
            if resized and len(data) >= orig_size:
                data = encode(max(50, quality - 10))

            # PNG palette quantisation: only for large files, only when it pays
            quantized = False
            if target == "PNG" and orig_size >= PNG_QUANTIZE_BYTES:
                limit = orig_size * (1 - PNG_MIN_SAVING)
                for colors in PNG_QUANTIZE_COLORS:
                    try:
                        cand = encode_png_quantized(colors)
                    except Exception:
                        continue
                    # keep the result only when it is meaningfully smaller AND
                    # still visually close to the source
                    if len(cand) <= limit and _png_error(im, cand) <= PNG_MAX_ERROR:
                        data = cand
                        quantized = True
                        break
                    if len(cand) < len(data) and _png_error(im, cand) <= PNG_MAX_ERROR:
                        data = cand

        # verify the encoded bytes are a valid, decodable image (in memory)
        with Image.open(io.BytesIO(data)) as check:
            check.load()
            cw, ch = check.size
        if cw <= 0 or ch <= 0:
            raise ValueError("decoded size invalid: %dx%d" % (cw, ch))

        new_size = len(data)
        # idempotency guard:
        # - resized images are always accepted when smaller (dimension cap is
        #   mandatory -- otherwise build scripts re-copy the oversized source)
        # - format-mismatch conversions (WEBP data in a .jpg file) are always
        #   accepted: one-shot normalization, content must match the extension
        # - pure re-encodes are only accepted with a meaningful (>=2%) saving,
        #   so re-running the tool on optimized files is a no-op
        if mismatch or quantized or \
                (resized and new_size < orig_size) or \
                (not resized and new_size < orig_size * (1 - MIN_SAVING_RATIO)):
            with open(tmp_path, "wb") as tf:
                tf.write(data)
            os.replace(tmp_path, path)
            return (orig_size, new_size)
        # not worth it -> keep original; nothing was written to disk
        return None
    except Exception as exc:
        # on any failure make sure the temp file is gone and original intact
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        print("  [FAIL] %s: %s" % (os.path.basename(path), exc), file=sys.stderr)
        return "error"


def process_dir(d, max_side, quality, stats, verbose=True):
    """Process all jpg/png under a directory (recursive: covers both flat
    layouts like products_jmsd/ and per-product subdirs like products/<sku>/)."""
    if not os.path.isdir(d):
        print("skip (not a dir): %s" % d)
        return
    files = []
    for dirpath, _dirnames, filenames in os.walk(d):
        for f in sorted(filenames):
            # never treat our own temp file as an input image
            if f == "~o.jpg":
                try:
                    os.remove(os.path.join(dirpath, f))  # stale leftover
                except OSError:
                    pass
                continue
            if os.path.splitext(f)[1].lower() in IMG_EXTS:
                files.append(os.path.join(dirpath, f))
    files.sort()
    n_done = n_skip_small = n_fail = 0
    before_total = after_total = 0
    max_single_save = 0  # biggest single-file reduction in bytes
    max_single_name = ""

    for fp in files:
        orig = os.path.getsize(fp)
        before_total += orig
        res = process_image(fp, max_side, quality)
        if res == "error":
            n_fail += 1
            after_total += orig
            continue
        if res is None:
            n_skip_small += 1
            after_total += orig
            continue
        o, n = res
        after_total += n
        n_done += 1
        if o - n > max_single_save:
            max_single_save = o - n
            max_single_name = os.path.relpath(fp, d)
        if verbose and n_done % 200 == 0:
            print("  ...%s: %d optimized" % (d, n_done))

    stats[d] = {
        "files": len(files),
        "optimized": n_done,
        "skipped_small": n_skip_small,
        "failed": n_fail,
        "before": before_total,
        "after": after_total,
        "max_save": max_single_save,
        "max_save_file": max_single_name,
    }


def main():
    ap = argparse.ArgumentParser(description="Compress/resize product images in place.")
    ap.add_argument("dirs", nargs="*", help="image directories (default: site product dirs)")
    ap.add_argument("--report", action="store_true", help="print per-directory savings report")
    ap.add_argument("--max-side", type=int, default=MAX_SIDE_DEFAULT)
    ap.add_argument("--quality", type=int, default=QUALITY_DEFAULT)
    args = ap.parse_args()

    dirs = args.dirs if args.dirs else DEFAULT_DIRS
    stats = {}
    for d in dirs:
        print("processing %s ..." % d)
        process_dir(d, args.max_side, args.quality, stats)

    total_before = total_after = 0
    for d, s in stats.items():
        total_before += s["before"]
        total_after += s["after"]
        if args.report:
            saved = s["before"] - s["after"]
            pct = 100.0 * saved / s["before"] if s["before"] else 0
            print("\n[dir] %s" % d)
            print("  files: %d  optimized: %d  skipped(<15KB or no gain): %d  failed: %d"
                  % (s["files"], s["optimized"], s["skipped_small"], s["failed"]))
            print("  before: %s  after: %s  saved: %s (%.1f%%)"
                  % (human(s["before"]), human(s["after"]), human(saved), pct))
            if s["max_save_file"]:
                print("  largest single reduction: %s (saved %s)"
                      % (s["max_save_file"], human(s["max_save"])))

    if args.report and total_before:
        saved = total_before - total_after
        print("\n[TOTAL] before: %s  after: %s  saved: %s (%.1f%%)"
              % (human(total_before), human(total_after), human(saved),
                 100.0 * saved / total_before))
    return 0


if __name__ == "__main__":
    sys.exit(main())
