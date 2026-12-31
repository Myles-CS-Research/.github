"""Generate both profiles from one ordered public inventory and a few editorial choices."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import re

import areas
import plates

MARKER = "<!-- directory:areas -->"
INDEX = re.compile(r"<!-- directory:([0-9a-f]{32}):([0-9a-f]{32}) -->\n")
SOURCES = ("projects.py", "area_directory.py", "areas.py", "plates.py", "artwork.json")


def digest(data):
    return sha256(data).hexdigest()[:32]


def catalogue_key(rows):
    # Push time invalidates link checks. It never affects display order.
    keys = ("id", "name", "default_branch", "created_at", "pushed_at", "description")
    fields = [([r.get(k) for k in keys], sorted(r.get("topics") or [])) for r in rows]
    root = Path(__file__).parent
    code = [(f, digest((root / f).read_bytes())) for f in SOURCES]
    return digest(json.dumps((code, fields), ensure_ascii=False).encode())


def cache_valid(original, api, key, folder):
    # Only skip network reads if both the inputs and the last generated text are intact.
    body = api.BLOCK.search(original).group(0).replace("\r\n", "\n")
    body = body[len(api.START)+1:-len(api.END)]
    marker = INDEX.match(body)
    if not marker or marker[1] != key or marker[2] != digest(body[marker.end():].encode()) or "\n### " in body:
        return False
    art = folder / "art" / "auto"
    return all((art / name).is_file() and not (art / name).is_symlink()
               for name in re.findall(r'/art/auto/([a-z0-9-]+\.svg)', body))


def project_card(api, org, row, read):
    """Retrieve new titles and verified links, without copying project files."""
    branch = row.get("default_branch") or ""
    base = f"https://github.com/{org}/{row['name']}"
    raw = f"https://raw.githubusercontent.com/{org}/{row['name']}/{branch}/"
    can_read = re.fullmatch(r"[A-Za-z0-9_.-]+", branch) and branch not in (".", "..")
    docs = api.introductions(org, row, read) if can_read else ("", "")
    chinese = bool(docs[1])
    materials = {}
    for doc in docs:
        for kind, target in api.materials(doc):
            if kind not in materials and read(raw + target, "HEAD"):
                materials[kind] = target

    cards = {}
    for i, lang in enumerate(("en", "zh")):
        zh = lang == "zh"
        art = f"https://raw.githubusercontent.com/{org}/.github/main/profile/art/"
        home = base + f"/blob/{branch}/README.zh.md" if zh and chinese else base
        title = api.label(row, lang, docs[i])
        if zh and not re.search(r"[\u3400-\u9fff]", title) and docs[0]:
            title = api.label(dict(row, description=""), "en", docs[0])
        buttons = [(home, "open-" + lang, "项目" if zh else "Project")]
        for kind, label in (("pdf", "PDF"), ("lean", "Lean")):
            if kind in materials:
                buttons.append((base + "/blob/" + branch + "/" + materials[kind], kind, label))
        links = []
        for href, icon, label in buttons:
            image = f'<img src="{art}{icon}.svg" height="34" alt="{label}">'
            links.append(f'<a href="{href}">{image}</a>')
        cards[lang] = escape(title, quote=False) + "<br>\n" + "".join(links)
    return docs, cards


def order(field, rows, placement):
    groups = defaultdict(list)
    for row in rows:
        groups[placement[row["id"]].area].append(row["id"])
    keys = [k for k in areas.AREAS[field] if groups.get(k)]
    keys += sorted(set(groups) - set(keys) - {"studies"})
    if groups.get("studies"):
        keys.append("studies")
    return [(k, groups[k]) for k in keys]


def render(api, org, field, plan, placement, cards, paths, lang):
    art = f"https://raw.githubusercontent.com/{org}/.github/main/profile/art/"
    zh = lang == "zh"
    if not plan:
        return "\n" + ("项目公开后会自动列在这里。" if zh else
                       "Projects will appear here as I publish them.") + "\n\n"
    parts = []
    for key, ids in plan:
        name = escape(areas.title(field, key, lang))
        if key in paths:
            heading = api.section_heading(art + paths[key] + "-" + lang, lang, name)
        else:
            heading = "### " + name
        parts.append(heading)
        entries = []
        for rid in ids:
            subject = placement[rid].subject
            tag = escape(areas.title(field, subject, lang)) + "&ensp;·&ensp;" if subject else ""
            entries.append(tag + cards[rid][lang])
        # Avoid a disclosure control for a lone extra item.
        limit = 2 if len(entries) > 3 else len(entries)
        parts.extend(entries[:limit])
        n = len(entries) - limit
        if n:
            summary = f"展开其余 {n} 项" if zh else f"Show {n} more"
            parts.append("<details>\n<summary>" + summary + "</summary>\n\n" +
                         "\n\n".join(entries[limit:]) + "\n\n</details>")
    return "\n" + "\n\n".join(parts) + "\n\n"


def verify(api, org, body, expected):
    links = re.findall(rf'<a href="https://github\.com/{re.escape(org)}/([\w.-]+)'
                       r'(?:/blob/[^/"]+/README\.zh\.md)?">', body)
    if links != expected or len(set(links)) != len(expected):
        raise ValueError("Project links do not match the public directory order")
    if body.count("<details>") != body.count("</details>"):
        raise ValueError("Unclosed project section")


def update(api, org, folder, documents, get, read):
    field = org.split("-")[1]
    for original, lang, page in documents.values():
        if (page.covered - {".github"} or original.count(MARKER) != 1 or MARKER not in page.before):
            raise ValueError("Expected a single bilingual directory without external project entries")
    rows = api.public_projects(org, set(), get)
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows) or any(type(k) is not int or k <= 0 for k in by_id):
        raise ValueError("Duplicate or invalid public ID")
    key = catalogue_key(rows)
    if all(cache_valid(text, api, key, folder) for text, _, _ in documents.values()):
        print(org, len(rows), "projects, directory unchanged")
        return

    fetch = cache(read)
    def prepare(row):
        return project_card(api, org, row, fetch)
    intros, cards = {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row, (intro, card) in zip(rows, pool.map(prepare, rows)):
            intros[row["id"]] = intro
            cards[row["id"]] = card
    placement = areas.plan(field, rows, intros)
    plan = order(field, rows, placement)
    expected = [by_id[rid]["name"] for _, ids in plan for rid in ids]
    if Counter(expected) != Counter(row["name"] for row in rows):
        raise ValueError("Missing, duplicate or unexpected repository")
    paths, assets = plates.directory([k for k, _ in plan])
    images = api.asset_changes(folder, assets)
    updates = {}
    for path, (original, lang, page) in documents.items():
        body = render(api, org, field, plan, placement, cards, paths, lang)
        verify(api, org, body, expected)
        stamp = f"<!-- directory:{key}:{digest(body.encode())} -->\n"
        text = page.before + (stamp + body).replace("\n", page.newline) + page.after
        api.parse(text, org)
        if text != original:
            updates[path] = text
    for path, image in images.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image.encode())
    for path, text in updates.items():
        path.write_bytes(text.encode())
    print(org, len(rows), "projects", len(plan), "visible areas", len(images), "illustrations",
          len(updates), "profiles changed")
