"""Broad areas for the computer science directory."""
from collections import Counter
from dataclasses import dataclass
import re

AREAS = {
    "CS": {
        "algorithms": ("Algorithms", "算法与复杂性"),
        "data-structures": ("Data structures", "数据结构"),
        "automata": ("Automata", "自动机与形式语言"),
        "languages": ("Programming languages", "编程语言"),
        "verification": ("Verification", "形式化方法"),
        "systems": ("Systems", "计算机系统"),
        "networks": ("Networks", "计算机网络"),
        "databases": ("Databases", "数据库"),
        "software": ("Software engineering", "软件工程"),
        "graphics": ("Graphics", "图形学"),
        "interaction": ("Interaction", "人机交互"),
    }
}
SIGNALS = {
    "algorithms": ("algorithm", "algorithms", "output sensitive", "computational complexity",
                   "time complexity", "space complexity", "complexity theory", "graph algorithms",
                   "approximation algorithms", "online algorithms", "string matching", "sorting",
                   "算法", "时间复杂度", "空间复杂度", "计算复杂性"),
    "data-structures": ("data structures", "data structure", "range query", "range queries",
                        "search trees", "dynamic dictionaries", "数据结构", "区间查询"),
    "automata": ("automata theory", "finite automata", "finite state transducers", "formal languages",
                 "regular languages", "automata", "形式语言", "自动机理论"),
    "languages": ("programming languages", "compilers", "compiler design", "type systems",
                  "operational semantics", "编程语言", "编译原理", "类型系统"),
    "verification": ("model checking", "program verification", "static analysis",
                     "program logic", "程序验证", "模型检测", "静态分析"),
    "systems": ("operating systems", "distributed systems", "computer architecture", "concurrency",
                "memory consistency", "操作系统", "分布式系统", "计算机体系结构"),
    "networks": ("computer networks", "network protocols", "congestion control", "packet routing",
                 "计算机网络", "网络协议", "拥塞控制"),
    "databases": ("database", "databases", "query optimization", "relational algebra",
                  "database systems", "数据库", "查询优化"),
    "software": ("software engineering", "software testing", "program repair", "software maintenance",
                 "软件工程", "软件测试", "程序修复"),
    "graphics": ("computer graphics", "ray tracing", "rasterization", "计算机图形学", "光线追踪"),
    "interaction": ("human computer interaction", "user interfaces", "interaction design", "人机交互"),
}


def title(field, key, lang):
    if key == "studies":
        return "独立课题" if lang == "zh" else "Independent studies"
    pair = AREAS[field].get(key)
    return pair[int(lang == "zh")] if pair else key.replace("-", " ").capitalize()


def signals(text):
    value = re.sub(r"[\s_\-‐‑–—]+", " ", clean_evidence(text).casefold())
    return {key for key, phrases in SIGNALS.items()
            if any(p in value and (not p.isascii() or
                   re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", value))
                   for p in phrases)}


def primary(field, row, en="", zh=""):
    tags = {t.casefold() for t in row.get("topics") or () if isinstance(t, str)}
    areas = AREAS[field].keys()
    explicit = {t[5:] for t in tags if t.startswith("area-") and t[5:] in areas}
    if explicit:
        return next(iter(explicit)) if len(explicit) == 1 else ""
    direct = tags & areas
    if len(direct) == 1:
        return next(iter(direct))
    score = Counter()
    for weight, source in ((12, (readme_title(en), readme_title(zh))),
                           (10, (row["name"],)), (7, tags), (4, (row.get("description"),))):
        for key in set().union(*(signals(s) for s in source)):
            score[key] += weight
    best = score.most_common(2)
    if not best or (len(best) == 2 and best[0][1] == best[1][1]):
        return ""
    return best[0][0]


def clean_evidence(text):
    if not isinstance(text, str) or not text:
        return ""
    # URLs, badges and cross-references do not describe this repository.
    return re.sub(r"<a\b[^>]*>.*?(?:</a>|\Z)|<!--.*?(?:-->|\Z)"
                  r"|(?:(?:(?:https?|ftp):)?//|www\.|\b(?:[\w-]+\.)+[a-z]{2,}[/?#])\S+"
                  r"|!?\[[^\]\n]*\](?:\([^\n)]*\)|\[[^\]\n]*\])?"
                  r"|<[^>\n]*>|`[^`\n]*`", " / ", text[:8192], flags=re.I).strip(" /")


_INSTRUCTIONS = re.compile(
    r"\b(?:readme|requirements?|install(?:ation)?|quick ?start|getting started|usage|how to|"
    r"reproduc(?:e|tion|ibility)|setup|build|dependencies|related work|references|license)\b"
    r"|自述文件|阅读说明|使用说明|读我|安装|运行方法|复现步骤|快速开始|依赖|下载|参考文献|相关工作|许可协议",
    re.I,
)


def _front(text):
    """Keep only a project heading and opening prose, never later sections."""
    if not isinstance(text, str):
        return "", ""
    text = text[:8192].lstrip("\ufeff").replace("\r\n", "\n")
    text = re.sub(r"\A---[ \t]*\n.*?(?:\n---[ \t]*(?:\n|$)|\Z)", "", text, flags=re.S)
    text = re.sub(r"<!--.*?(?:-->|\Z)|<(a|pre|code|script|style|details)\b[^>]*>.*?(?:</\1>|\Z)",
                  "", text, flags=re.S | re.I)
    lines = text.splitlines()
    fence = title = ""
    prose = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence) and not stripped.strip(fence[0]):
                fence = ""
            continue
        opening = re.match(r"^(`{3,}|~{3,})", stripped)
        if opening:
            fence = opening[1]
            continue
        if not stripped or line.startswith(("    ", "\t")) or stripped.startswith((">", "|", "[", "![")):
            continue
        if _INSTRUCTIONS.search(stripped):
            break
        heading = re.match(r"^#\s+(.+)", stripped)
        setext = i + 1 < len(lines) and re.fullmatch(r"=+", lines[i+1].strip())
        if not title and not prose and (heading or setext):
            title = (heading[1] if heading else stripped)[:180]
        elif stripped.startswith("#"):
            break
        elif not re.fullmatch(r"[=-]+", stripped):
            prose.append(stripped)
    return title, " / ".join(prose)[:1200]


def readme_title(text):
    """Opening Markdown title without examples, instructions, links or code."""
    return clean_evidence(_front(text)[0])


# Ignore infrastructure and common publication words.
GENERAL = frozenset("""
draft drafts working release releases public setup local getting started start
guide guides templates basics document documents documentation docs under review
misc other miscellaneous various files repository stable version versions latest
package packages project personal home website blog assets pages tutorial tutorials
github readme repo repos repositories research lab labs project projects
demo example examples sample starter template collection archive notes data results
model models toolkit tool tools experiment experiments test tests benchmark
benchmarks scripts library code open source work study studies personal
application programming package simulation solver paper papers challenge
analysis theoretical numerical method methods introduction foundations practical
learning deep neural network networks computer science intelligence machine
python java julia cpp rust javascript markdown latex typst lean leanprover theorem
proof proofs formal formalization verification math mathematics mathematical
physics physical for and with the from using new old short long first
""".split())
PHRASE = re.compile(r'[a-z]{3,}(?:-[a-z]{3,}){1,2}')
TEMPLATE = re.compile(
    r'\b(?:templates?|boilerplate|placeholder|starter kit|hello world|coming soon|'
    r'under construction|quick start|getting started|work in progress)\b'
    r'|仓库模板|项目模板|使用说明|快速开始|待完善', re.I)


def emerging_terms(row, intro, zh=''):
    """Require an explicit compound topic or prefix plus a matching title or description."""
    name = row['name'].lower().replace('_', '-')
    prefix = '-'.join(name.split('-')[:2])
    tags = {t for t in (row.get('topics') or []) if isinstance(t, str)}
    sources = (readme_title(intro), readme_title(zh), clean_evidence(row.get('description')))
    # A separator in a URL or a boundary between sources cannot join two words.
    sources = [re.sub(r'[ \t_\-‐‑–—]+', ' ', text.lower()) for text in sources]
    evidence = [text for text in sources if text and not TEMPLATE.search(text)]
    for term in sorted(tags | {prefix}):
        if not PHRASE.fullmatch(term) or len(term) > 21:
            continue
        words = term.split('-')
        if len(set(words)) < len(words) or GENERAL.intersection(words):
            continue
        phrase = re.compile(r'(?<![a-z0-9])' + ' '.join(words) + r'(?![a-z0-9])')
        if any(phrase.search(text) for text in evidence):
            yield term


# Ambiguous claims do not turn a language, framework or publishing tool into a field.
PROMOTE = 5
STOP = GENERAL | set("formal verification mathlib theorem proving proofs prover type checked checking open source reproducible manuscript programming code citation examples public repository".split())


@dataclass(frozen=True)
class Placement:
    area: str
    subject: str = ""


def plan(field, projects, intros):
    choices, unknown = {}, {}
    for row in projects:
        k = row["id"]
        en, zh = intros.get(k, ("", ""))
        area = primary(field, row, en, zh)
        if area:
            choices[k] = Placement(area)
        else:
            terms = set(emerging_terms(row, en, zh))
            terms = {t for t in terms if not STOP.intersection(t.split("-"))
                     and t not in AREAS[field] and t != "studies"
                     and PHRASE.fullmatch(t) and max(map(len, t.split("-"))) <= 13}
            unknown[k] = next(iter(terms)) if len(terms) == 1 else ""
    counts = Counter(unknown.values())
    for k, term in unknown.items():
        promote = term and counts[term] >= PROMOTE
        choices[k] = Placement(term if promote else "studies", "" if promote else term)
    return choices
