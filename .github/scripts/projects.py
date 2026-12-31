"""Update only the marked sections in this organization's two public profiles."""

from dataclasses import dataclass
import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen


OWNERS = {"Myles-CS-Research": 376101999}
PROFILE = Path(__file__).resolve().parents[2] / "profile"
PROFILES = {"README.md": "en", "README.zh.md": "zh"}
START = "<!-- projects:auto:start -->"
END = "<!-- projects:auto:end -->"
BLOCK = re.compile(rf"^{START}(\r?\n).*?^{END}(?=\r?$)", re.MULTILINE | re.DOTALL)


def get_json(path):
    url = "https://api.github.com/" + path
    request = Request(url, headers={"Accept": "application/vnd.github+json",
                                    "User-Agent": "Myles-public-project-list"})
    # Use the job token only for this organization's public listing. Never forward it.
    owner, _, repo = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    if (os.environ.get("GITHUB_ACTIONS") == "true" and owner in OWNERS and repo == ".github"
            and path.partition("?")[0] in {f"orgs/{owner}", f"orgs/{owner}/repos"}
            and (token := os.environ.get("GH_TOKEN"))):
        request.add_unredirected_header("Authorization", "Bearer " + token)
    with urlopen(request, timeout=15) as response:
        if response.status != 200 or response.url != url:
            raise ValueError("Unexpected GitHub response")
        return json.load(response)


def public_projects(org, covered, get=get_json):
    owner_id = OWNERS[org]
    info = get(f"orgs/{org}")
    count = info["public_repos"]
    if info["id"] != owner_id or type(count) is not int or count < 1:
        raise ValueError("Unexpected organization or public repository count")

    seen, projects = set(), []
    # Check completeness before filtering out forks and the profile itself.
    for offset in range(0, count, 100):
        rows = get(f"orgs/{org}/repos?type=public&sort=created&direction=asc"
                   f"&per_page=100&page={offset // 100 + 1}")
        if not isinstance(rows, list) or len(rows) != min(100, count - offset):
            raise ValueError("Incomplete public repository listing")
        for repo in rows:
            name = repo["name"]
            key = name.lower()
            if (repo["owner"]["id"] != owner_id or repo["owner"]["login"] != org
                    or repo["private"] is not False or repo["visibility"] != "public"
                    or type(repo["fork"]) is not bool or key in seen
                    or not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or key in {".", ".."}):
                raise ValueError("Unexpected or duplicate repository")
            seen.add(key)
            if key == ".github" or key in covered or repo["fork"] or repo.get("disabled"):
                continue
            # GitHub's size estimate can lag behind the first push.
            if not repo["size"] or not repo["pushed_at"]:
                branches = get(f"repos/{org}/{name}/branches?per_page=1")
                if not isinstance(branches, list) or (branches and not branches[0]["name"]):
                    raise ValueError("Unexpected branches response")
                if not branches:
                    continue
            projects.append(repo)
    if ".github" not in seen:
        raise ValueError("Missing profile repository in public listing")
    return sorted(projects, key=lambda repo: (repo["created_at"], repo["name"]), reverse=True)


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a" and (href := dict(attrs).get("href")):
            self.urls.append(href)


def prose(text):
    return re.sub(r"<!--.*?-->|^ *```.*?^ *```[^\n]*|^ *~~~.*?^ *~~~[^\n]*",
                  "", text, flags=re.DOTALL | re.MULTILINE)


def links(text):
    """Explicit HTML/Markdown destinations. Do not treat thumbnail sources as links."""
    text = prose(text)
    text = re.sub(r"`[^`\n]+`|!\[[^]\n]*\]\([^)\n]*\)", "", text)
    anchors = Anchors()
    anchors.feed(text)
    anchors.close()
    yield from anchors.urls
    text = re.sub(r"</?[a-zA-Z][\w-]*(?:\s+[^>]*)?/?>", "", text)
    for m in re.finditer(r"""\]\(\s*(?:<([^<>\n]+)>|([^\s<>()]+))(?:\s+["'][^"\n']*["'])?\s*\)""", text):
        yield m[1] or m[2]
    yield from re.findall(r"""(?:^|[ \t]|<|^\s*\[[^\]]+\]:\s*<?)(https?://[^\s<>"')]+)""",
                          text, re.I | re.MULTILINE)


@dataclass
class Profile:
    before: str
    after: str
    newline: str
    covered: set


def parse(text, org):
    match = BLOCK.search(text)
    if text.count(START) != 1 or text.count(END) != 1 or not match:
        raise ValueError("Expected one pair of standalone project markers")
    before, after = text[:match.end(1)], text[match.end() - len(END):]
    if text.count("<!-- projects:auto:") != 2:
        raise ValueError("Unexpected directory markers")
    names = set()
    for link in links(before + after):
        match_url = re.match(r"https?://github\.com/([\w.-]+)/([\w.-]+)(?:[/?#]|$)", link, re.I | re.ASCII)
        if match_url and match_url[1].lower() == org.lower():
            names.add(match_url[2].lower().removesuffix(".git"))
    return Profile(before, after, match[1], names)


def raw_file(url, method):
    """Read public Markdown as text, or check a file without downloading it."""
    try:
        with urlopen(Request(url, method=method), timeout=10) as response:
            if response.status != 200 or response.url != url:
                raise ValueError("Unexpected file response")
            if method == "HEAD":
                return True
            data = response.read(512 * 1024 + 1)
            if len(data) <= 512 * 1024:
                return data.decode("utf-8-sig", errors="replace")
    except HTTPError as error:
        if error.code != 404:
            raise
    return None


def materials(text):
    """Keep a single unambiguous relative path per type, never an arbitrary URL."""
    candidates = {"pdf": set(), "lean": set()}
    for href in links(text):
        path = unquote(href.split("#", 1)[0]).removeprefix("./")
        if (not re.fullmatch(r"[\w./ +()-]+", path)
                or any(part in ("", ".", "..") for part in path.split("/"))):
            continue
        for ext in candidates:
            if path.lower().endswith("." + ext):
                candidates[ext].add(quote(path, safe="/"))
    for kind, paths in candidates.items():
        if len(paths) == 1:
            yield kind, next(iter(paths))


def plain(text, lang):
    chinese = bool(re.search(r"[\u3400-\u9fff]", text))
    return (chinese == (lang == "zh") and re.fullmatch(r"[\w ,.'’()?!+;:，。；：（）、？…—×≤=–-]{1,150}", text)
            and not re.search(r"_|\bwww\.|^\d+[.)] |^[-+]|^\W+$", text, re.I))


def label(project, lang, readme=None):
    text = " ".join((project.get("description") or "").split())
    if plain(text, lang):
        return text
    if lang == "zh" and readme:
        # Prefer a clearly stated question in the introduction. Don't infer one.
        for line in prose(readme).splitlines()[:30]:
            if line.startswith(("    ", "\t")):
                continue
            line = re.sub(r"^(?:#{1,6}|[-*])\s+", "", line.strip())
            line = re.sub(r"^\*\*(.+)\*\*$", r"\1", line)
            line = re.sub(r"^(?:核心问题|研究问题|问题)\s*[:：]\s*", "", line)
            if (re.fullmatch(r"[^。？！?!]{4,79}[？?]", line) and plain(line, lang)
                    and not re.search(r"安装|运行|复现|编译|下载|部署|贡献|联系|仓库|使用方法|快速开始", line)):
                return line
    if readme:
        # A human title is more useful than expanding a technical slug.
        heading = re.search(r"^# +([^\n\r]+)", prose(readme), re.MULTILINE)
        if heading:
            title = heading[1].strip()
            if (4 <= len(title) <= 110 and plain(title, lang)
                    and title.casefold() not in {"readme", "overview", "introduction", "installation", "license"}):
                return title
    name = re.sub(r"[-_]+", " ", project["name"]).strip()
    return name[:1].upper() + name[1:] if name else "Project"


def section_heading(art, lang, title):
    # GitHub reserves different space for the organization sidebar and file viewer.
    sizes = [(368, "xs"), (512, "m"), (979 if lang == "en" else 749, "tab")]
    lines = ["<picture>"]
    for width, suffix in sizes:
        media = f"(max-width: {width}px)"
        image = f"{art}-{suffix}.svg"
        lines += [
            f'  <source media="{media} and (prefers-color-scheme: dark)" srcset="{image}#night">',
            f'  <source media="{media}" srcset="{image}">',
        ]
    lines += [
        f'  <source media="(prefers-color-scheme: dark)" srcset="{art}.svg#night">',
        f'  <img width="100%" src="{art}.svg" alt="{title}">',
        "</picture>",
    ]
    return "\n".join(lines)


def introductions(org, row, read):
    branch = row.get("default_branch") or ""
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", branch) or branch in {".", ".."}:
        return "", ""
    base = f"https://raw.githubusercontent.com/{org}/{row['name']}/{branch}/README"
    return tuple((read(base + suffix, "GET") or "")[:8192] for suffix in (".md", ".zh.md"))


def asset_changes(folder, assets):
    if not assets:
        return {}
    art = folder / 'art'
    output = art / 'auto'
    if art.is_symlink() or output.is_symlink():
        raise ValueError("Expected ordinary directories for generated art")
    changes = {}
    for name, svg in assets.items():
        if not re.fullmatch(r'[a-z][a-z0-9-]{0,45}-(?:en|zh)(?:-xs|-m|-tab)?\.svg', name):
            raise ValueError("Unexpected illustration name")
        path = output/name
        if path.is_symlink():
            raise ValueError("Unexpected illustration link")
        if not path.exists() or path.read_bytes() != svg.encode("utf8"):
            changes[path] = svg
    return changes


def sync(org, folder, get=get_json, read=raw_file):
    # Validate both profiles before fetching anything or changing either file.
    documents = {}
    for filename, lang in PROFILES.items():
        path = folder / filename
        if folder.is_symlink() or path.is_symlink():
            raise ValueError("Expected regular profile files")
        text = path.read_bytes().decode("utf-8")
        documents[path] = (text, lang, parse(text, org))
    import sys
    import area_directory
    area_directory.update(sys.modules[__name__], org, folder, documents, get, read)


if __name__ == "__main__":
    owner, _, repository = os.environ["GITHUB_REPOSITORY"].partition("/")
    if owner not in OWNERS or repository != ".github" or os.environ["GITHUB_REF"] != "refs/heads/main":
        raise SystemExit("Run only in the organization's .github repository on main")
    sync(owner, PROFILE)
