"""Fluidity Studio's inspiration: what a picture or an animation suggests.

From a still picture: a four-colour palette (median-cut colour quantisation,
ordered from the darkest to the brightest) and a guess at which motion suits
it, from its colours.

From an animation (GIF, animated WebP or PNG): also how it moves. Frames are
shrunk and, for each pair of neighbouring frames, the shift that best lines
them up is found by trying every small shift (block matching). The average
shift is the dominant motion; what is left over after shifting is how much
the picture churns (turbulence); and the animation's length is a natural loop.

Nothing here needs a display: it is plain Python with Pillow.
"""

import colorsys

from PIL import Image, ImageChops, ImageSequence, ImageStat

SMALL = (64, 40)
MAX_FRAMES = 48


def _rgb_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c))) for c in rgb))


def _luma(rgb):
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def palette(im, n=4):
    """N different colours that represent IM, darkest first. A colour has to
    cover a fair share of the picture to be chosen, but the brightest one is
    always kept, as the accent; with too few, in-betweens are blended."""
    small = im.convert("RGB")
    small.thumbnail((160, 160))
    q = small.quantize(colors=10, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:10 * 3]
    counts = sorted(q.getcolors(), reverse=True)            # (count, index)
    colours = [(c, tuple(pal[i * 3:i * 3 + 3])) for c, i in counts]
    total = sum(c for c, _ in colours) or 1

    def distinct(rgbs):
        out = []
        for rgb in rgbs:
            if all(sum(abs(x - y) for x, y in zip(rgb, o)) > 36 for o in out):
                out.append(rgb)
        return out

    common = distinct([rgb for c, rgb in colours if c / total > 0.03]) or [colours[0][1]]
    brightest = max((rgb for _c, rgb in colours), key=_luma)
    darkest = min((rgb for _c, rgb in colours), key=_luma)
    chosen = sorted(distinct(common + [brightest]), key=_luma)
    if len(chosen) < n:
        # line art: the lines are few pixels but they are the point; take the
        # rarer colours too (most frequent first), then the darkest
        chosen = sorted(distinct(chosen + [rgb for _c, rgb in colours] + [darkest]), key=_luma)
    if len(chosen) > n:                                     # keep the spread, ends included
        step = (len(chosen) - 1) / (n - 1)
        chosen = [chosen[round(i * step)] for i in range(n)]
    while len(chosen) < n:                                  # few colours: blend in-betweens
        gaps = [(_luma(b) - _luma(a), i) for i, (a, b) in enumerate(zip(chosen, chosen[1:]))]
        if not gaps:
            chosen.append(tuple(min(255, c + 60) for c in chosen[0]))
            continue
        _gap, i = max(gaps)
        a, b = chosen[i], chosen[i + 1]
        chosen.insert(i + 1, tuple((x + y) / 2 for x, y in zip(a, b)))
    return [_rgb_hex(c) for c in chosen]


def _colour_stats(im):
    small = im.convert("RGB").resize(SMALL)
    hues = {"blue": 0, "green": 0, "warm": 0, "sand": 0, "grey": 0, "violet": 0}
    dark = bright = 0
    top_blue = 0
    glow_top = glow_bottom = 0                              # lit green or violet

    px = list(small.getdata())
    w, h = SMALL
    for i, (r, g, b) in enumerate(px):
        hh, ll, ss = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        deg = hh * 360
        if ll < 0.2:
            dark += 1
        if ll > 0.8:
            bright += 1
        if ll > 0.12 and ss > 0.3 and (80 <= hh * 360 < 180 or 260 <= hh * 360 < 330):
            if i // w < h // 2:
                glow_top += 1
            elif i // w >= h * 2 // 3:
                glow_bottom += 1
        if ss < 0.15:
            hues["grey"] += 1
        elif 180 <= deg < 260:
            hues["blue"] += 1
            if i // w < h // 3:
                top_blue += 1
        elif 70 <= deg < 170:
            hues["green"] += 1
        elif deg < 25 or deg >= 330:
            hues["warm"] += 1
        elif 25 <= deg < 55:
            hues["sand"] += 1
        elif 260 <= deg < 330:
            hues["violet"] += 1
    n = len(px)
    out = {k: v / n for k, v in hues.items()}
    out.update(dark=dark / n, bright=bright / n, sky=top_blue / max(1, n // 3),
               glow_top=glow_top / max(1, w * (h // 2)),
               glow_bottom=glow_bottom / max(1, w * (h - h * 2 // 3)))
    # the background: the most common colour (coarsely), and what sits on it
    coarse = {}
    for rgb in px:
        key = tuple(c // 32 for c in rgb)
        coarse[key] = coarse.get(key, 0) + 1
    bg_key, bg_count = max(coarse.items(), key=lambda kv: kv[1])
    bg = tuple(c * 32 + 16 for c in bg_key)
    features = [rgb for rgb in px if sum(abs(a - b) for a, b in zip(rgb, bg)) > 90]
    hue_bins = {}
    sat = 0.0
    for r, g, b in features:
        hh, ll, ss = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        sat += ss
        if ss > 0.3 and 0.15 < ll < 0.9:
            hue_bins[int(hh * 12)] = hue_bins.get(int(hh * 12), 0) + 1
    nf = max(1, len(features))
    out.update(flat=bg_count / n, bg_luma=_luma(bg), feature_sat=sat / nf,
               hues=sum(1 for v in hue_bins.values() if v / nf > 0.04))
    return out


def _frames(im):
    frames, durations = [], []
    for frame in ImageSequence.Iterator(im):
        frames.append(frame.convert("L").resize(SMALL))
        durations.append(frame.info.get("duration") or 100)
        if len(frames) >= MAX_FRAMES:
            break
    return frames, durations


def _best_shift(a, b, reach=4):
    """The (dx, dy) that best moves frame A onto frame B, and what is left over."""
    best = (None, 0, 0)
    w, h = a.size
    inner = (reach, reach, w - reach, h - reach)
    target = b.crop(inner)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            moved = a.crop((reach - dx, reach - dy, w - reach - dx, h - reach - dy))
            err = ImageStat.Stat(ImageChops.difference(moved, target)).mean[0]
            if best[0] is None or err < best[0]:
                best = (err, dx, dy)
    return best


def motion(im):
    """How an animation moves: dx, dy (fraction of the picture per second),
    churn (0 … 1, how much changes beyond the overall drift), seconds (its
    length) and frames. None for a still picture."""
    if getattr(im, "n_frames", 1) < 2:
        return None
    frames, durations = _frames(im)
    if len(frames) < 2:
        return None
    sx = sy = err = 0.0
    for a, b in zip(frames, frames[1:]):
        e, dx, dy = _best_shift(a, b)
        sx += dx
        sy += dy
        err += e
    pairs = len(frames) - 1
    seconds_per_frame = sum(durations[:len(frames)]) / len(frames) / 1000
    w, h = SMALL
    return {
        "dx": sx / pairs / w / max(seconds_per_frame, 0.01),
        "dy": sy / pairs / h / max(seconds_per_frame, 0.01),
        "churn": min(1.0, err / pairs / 25.0),
        "seconds": sum(d for d in durations) / 1000 if len(durations) < MAX_FRAMES
        else sum(durations[:MAX_FRAMES]) / 1000,
        "frames": getattr(im, "n_frames", len(frames)),
    }


def suggest(stats, move):
    """(preset, why, physics) for a picture's colours and its motion."""
    falling = move and move["dy"] > 0.05 and abs(move["dy"]) > 2 * abs(move["dx"])
    rising = move and move["dy"] < -0.05 and abs(move["dy"]) > 2 * abs(move["dx"])
    sideways = move and abs(move["dx"]) > 0.03 and abs(move["dx"]) > abs(move["dy"])
    churning = move and move["churn"] > 0.35
    wind = 0.0
    if move:
        wind = max(-1.0, min(1.0, move["dx"] / max(abs(move["dy"]), 0.05)))
    if falling:
        return "rain", "it moves downwards, like falling rain", {"wind": wind}
    if stats["sky"] > 0.5 and stats["bright"] > 0.1:
        return "clouds", "blue sky above, with white", \
            {"wind": max(-1.5, min(1.5, move["dx"] * 8)) if sideways else 0.6}
    # a dark night sky lit green or violet above darker land: the northern lights
    if stats["dark"] > 0.3 and stats["bright"] < 0.08 and stats["glow_top"] > 0.3 \
            and stats["glow_top"] > 1.5 * stats["glow_bottom"]:
        return "aurora", "a dark sky glowing green or violet, like the northern lights", {}
    # geometric art: a plain background with lines, dots or shapes on it
    if stats["flat"] > 0.55:
        if stats["bg_luma"] > 170:
            return "polyhedron", "dark lines on a light ground: line geometry", {}
        if stats["bg_luma"] < 60 and stats["hues"] >= 3:
            return "ripplerings", "bright colours of every hue on black", {}
        if stats["bg_luma"] < 60 and stats["feature_sat"] > 0.35:
            return "phyllotaxis", "glowing points of one colour on dark", {}
        if stats["bg_luma"] < 60:
            return "pulsegrid", "pale shapes on black: a geometric grid", {}
        return "pulsegrid", "shapes on a plain coloured ground", {}
    if rising and stats["grey"] > 0.4:
        return "smoke", "it rises, and its colours are greys", {"wind": wind}
    if stats["warm"] > 0.35 and stats["dark"] > 0.1:
        return "lava", "glowing reds and oranges against dark", \
            {"flow": min(2.0, 0.6 + abs(move["dx"]) * 6) if move else 1.0}
    if stats["sky"] > 0.5 and stats["bright"] > 0.1:
        return "clouds", "blue sky above, with white", \
            {"wind": max(-1.5, min(1.5, move["dx"] * 8)) if sideways else 0.6}
    if stats["sand"] > 0.35:
        return "sand", "sandy yellows and browns", {}
    if stats["blue"] > 0.3 and stats["dark"] > 0.25:
        return "water", "deep blues in the dark", {"choppiness": 1.0 if churning else 0.6}
    if stats["green"] > 0.35:
        return ("rain" if move else "leaves"), "greens, like foliage", {}
    if stats["warm"] > 0.3 or churning:
        return "ink", "rich colour that billows", \
            {"turbulence": 0.6 + 1.4 * move["churn"] if move else 1.0}
    if stats["grey"] > 0.6:
        return "lines", "mostly greys: drawn as flow lines", {}
    return "swirl", "nothing in particular: swirl the picture itself", {}


def _vivid(rgb, top=235):
    """RGB brightened until its strongest channel reaches TOP: the colour of
    a glow, not of the dim picture it was photographed in."""
    m = max(rgb) or 1
    return tuple(min(255, c * top / m) for c in rgb)


def aurora_colours(im, colours):
    """Colours for the northern lights from a picture: its darkest colour as
    the sky, the next as the land, its strongest green as the aurora, and its
    reddest or most violet colour (if it has one) as the aurora high up."""
    small = im.convert("RGB")
    small.thumbnail((120, 120))
    q = small.quantize(colors=16, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:16 * 3]
    rgbs = [tuple(pal[i * 3:i * 3 + 3]) for _c, i in q.getcolors()]

    def hls(rgb):
        return colorsys.rgb_to_hls(*(c / 255 for c in rgb))

    greens = [c for c in rgbs if 80 <= hls(c)[0] * 360 < 180 and hls(c)[2] > 0.25]
    reds = [c for c in rgbs if (hls(c)[0] * 360 >= 260 or hls(c)[0] * 360 < 20) and hls(c)[2] > 0.25]
    dark = [_hex_rgb(c) for c in colours[:2]]
    green = _vivid(max(greens, key=lambda c: hls(c)[2] * hls(c)[1]) if greens else (63, 242, 140))
    high = _vivid(max(reds, key=lambda c: hls(c)[2] * hls(c)[1]) if reds else (216, 64, 122), 220)
    return [_rgb_hex(c) for c in dark + [green, high]]


def _hex_rgb(text):
    return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))


def analyse(path):
    """Everything the Studio needs from PATH, as a dict:
    colors, preset, why, physics, loop (seconds or None), motion (or None)."""
    with Image.open(path) as im:
        move = motion(im)
        im.seek(0)
        still = im.convert("RGB")
    stats = _colour_stats(still)
    preset, why, physics = suggest(stats, move)
    loop = None
    if move:
        loop = max(4.0, min(120.0, move["seconds"]))
    colors = palette(still)
    if preset == "aurora":
        colors = aurora_colours(still, colors)
    return {"colors": colors, "preset": preset, "why": why, "physics": physics,
            "loop": loop, "motion": move, "stats": stats}
