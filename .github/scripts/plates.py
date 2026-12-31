"""Build static, bilingual chapter illustrations using only reviewed shapes."""

from functools import cache
from html import escape
from pathlib import Path
import json
import re
from xml.etree import ElementTree

import areas

ROOT = Path(__file__).parent
SIZES = {"-xs": (265, 52, 19.8, 19), "-m": (360, 60, 20.6, 20),
         "-tab": (546, 68, 22.5, 21.8), "": (776, 78, 23.6, 21.8)}


def num(x):
    return f'{x:.2f}'.rstrip('0').rstrip('.') if abs(x) > .005 else '0'


def frame(w, h, inner, title):
    day = '#152a43'
    night = '#e7f1ff'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>
<style>
svg{{color:{day}}}.b{{color:#185995}}.a{{color:#a34b0b}}.c{{color:#3e6d94}}
.core{{fill:currentColor}}
@media(prefers-color-scheme:dark){{.core{{fill:#fff}}}}
#night:target .core{{fill:#fff}}#day:target .core{{fill:currentColor}}
@media(prefers-color-scheme:light){{.s{{stroke-width:1.55px}}}}
@media(prefers-color-scheme:dark){{svg{{color:{night}}}.b{{color:#8fc7ff}}.a{{color:#ffc48d}}.c{{color:#b2ceee}}}}
#night:target{{color:{night}}}#night:target .b{{color:#8fc7ff}}#night:target .a{{color:#ffc48d}}#night:target .c{{color:#b2ceee}}
#day:target{{color:{day}}}#day:target .b{{color:#2564aa}}#day:target .a{{color:#b3550f}}#day:target .c{{color:#4b79a0}}
</style>
<defs>
<linearGradient id="s"><stop stop-color="#548ccc" stop-opacity="0"/><stop offset=".28" stop-color="#5689cd"/><stop offset=".57" stop-color="#a0bde3"/><stop offset=".78" stop-color="#e99e60"/><stop offset="1" stop-color="#d07833" stop-opacity="0"/></linearGradient>
<radialGradient id="blue"><stop stop-color="#d7f2ff"/><stop offset=".13" stop-color="#6aadff" stop-opacity=".9"/><stop offset=".4" stop-color="#4c96ff" stop-opacity=".36"/><stop offset="1" stop-color="#3877eb" stop-opacity="0"/></radialGradient>
<radialGradient id="gold"><stop stop-color="#fff6e6"/><stop offset=".12" stop-color="#ffc782" stop-opacity=".97"/><stop offset=".34" stop-color="#e78a43" stop-opacity=".51"/><stop offset="1" stop-color="#e07a49" stop-opacity="0"/></radialGradient>
</defs><g id="day"><g id="night">{inner}</g></g></svg>'''

# Measured Latin advances in ems keep English names legible on narrow screens.
ADVANCES = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz', (
    .675, .608, .625, .721, .521, .506, .701, .739, .295, .4, .614, .492, .928,
    .771, .759, .588, .759, .626, .548, .555, .707, .645, .969, .623, .581, .59,
    .525, .606, .474, .606, .535, .348, .606, .586, .265, .265, .528, .265, .889,
    .587, .601, .606, .606, .374, .435, .365, .587, .511, .76, .504, .512, .468,
)))


def lettering(title, words, size, width, height, chinese):
    """Fit one or two lines, leaving room for a complete diagram even at 222px."""
    gap = .29 * size
    unit = size / 20
    limit = width - {265: 107, 360: 141, 546: 212, 776: 256}[width]
    parts = []
    for word in title.split():
        if word in words:
            advance, path = words[word]
            piece = f'<path transform="scale({unit:.5f})" d="{path}"/>'
            advance *= unit
        elif re.fullmatch(r"[A-Za-z]{3,18}", word):
            advance = size * sum(ADVANCES[ch] for ch in word)
            piece = (f'<text text-rendering="geometricPrecision" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="{size}" '
                     f'font-weight="600" textLength="{num(advance)}" lengthAdjust="spacingAndGlyphs">'
                     f'{escape(word)}</text>')
        else:
            raise ValueError("No safe title lettering")
        parts.append((advance, piece))

    def length(line):
        return sum(p[0] for p in line) + max(0, len(line)-1) * gap

    lines = [parts]
    if length(parts) > limit and len(parts) > 1:
        split = min(range(1, len(parts)), key=lambda i: max(length(parts[:i]), length(parts[i:])))
        lines = [parts[:split], parts[split:]]
    used = max(length(line) for line in lines)
    if not 0 < used <= limit:
        raise ValueError("The heading would crowd the illustration")
    body = []
    for i, line in enumerate(lines):
        baseline = height/2 + size*(.35 if chinese else .34) + (i-(len(lines)-1)/2)*size*1.1
        x = 1
        for advance, piece in line:
            body.append(f'<g transform="translate({num(x)} {num(baseline)})" fill="currentColor">{piece}</g>')
            x += advance + gap
    return ''.join(body), used + 1


def compose(key, lang, suffix, shape, words):
    width, height, en, zh = SIZES[suffix]
    title = areas.title("CS", key, lang)
    chinese = lang == "zh" and not title.isascii()
    caption, right = lettering(title, words, zh if chinese else en, width, height, chinese)
    scale = min((width-right-10)/300, (height-3)/96)
    x, y = width-300*scale, (height-96*scale)/2
    if x-right < 9.9 or scale < .305:
        raise ValueError("Insufficient space for a complete study")
    middle = height/2
    start, end = right+11, x+6*scale
    span = min(end-start, 100 if width<=360 else 185)
    tail = end-span
    lines = [f'<path d="M{num(start)} {middle}H{num(end)}" opacity=".35"/>']
    if span>28:
        for i in (-2, -1, 1, 2):
            a, b = tail+span*.5, end-span*.25
            path = f'M{num(tail)} {middle} C{num(a)} {middle} {num(b)} {num(middle+i*min(8,span/13))} {num(end)} {middle}'
            lines.append(f'<path d="{path}" opacity="{.18 if abs(i)==2 else .32}"/>')
    ribbon = f'<g class="c" fill="none" stroke="currentColor">{"".join(lines)}</g>'
    study = f'<g transform="translate({num(x)} {num(y)}) scale({scale:.6f})">{shape}</g>'
    result = frame(width, height, caption + ribbon + study, title)
    if len(result.encode('utf8')) > 48*1024 or len(ElementTree.fromstring(result)) < 3:
        raise ValueError("Invalid artwork")
    return result


@cache
def book():
    return json.loads((ROOT / "artwork.json").read_text(encoding="utf8"))


def bundle(key):
    drawings = book()["drawings"]
    shape = drawings.get(key, drawings["studies"])
    return {f"{key}-{lang}{suffix}.svg": compose(key, lang, suffix, shape, book()["words"])
            for lang in ("en", "zh") for suffix in SIZES}


def directory(active):
    assets = {}
    paths = {}
    for key in active:
        try:
            files = bundle(key)
            expected = {f"{key}-{lang}{suffix}.svg" for lang in ("en", "zh") for suffix in SIZES}
            if set(files) != expected:
                raise ValueError("Incomplete heading set")
            for image in files.values():
                ElementTree.fromstring(image)
        except (ValueError, KeyError, OSError, IndexError, TypeError, ArithmeticError,
                ImportError, ElementTree.ParseError) as exc:
            # A bad optional illustration must never lose an area or its links.
            print(f"Using a text heading for {key} ({type(exc).__name__}).")
            continue
        assets.update(files)
        paths[key] = "auto/" + key
    return paths, assets
