"""Offline tests with synthetic public repository rows and no GitHub credentials."""
import tempfile
from datetime import date
from pathlib import Path
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
import shutil

import areas
import inventory
import plates
import projects

ORG, = projects.OWNERS
OWNER = {"login": ORG, "id": projects.OWNERS[ORG]}


def repo(name="demo", rid=2, **overrides):
    return dict(dict(id=rid, name=name, owner=OWNER, visibility="public", private=False,
                     size=1, fork=False, default_branch="main", created_at="2026-01-01",
                     pushed_at="2026-02-02", topics=["algorithms"]), **overrides)


class Directory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name) / "profile"
        shutil.copytree(projects.PROFILE, self.profile)
        self.rows = [repo(".github", 1)]
        self.en = self.profile / "README.md"
        self.zh = self.profile / "README.zh.md"
        self.calls = []

    def api(self, path):
        if path == "orgs/" + ORG:
            return dict(OWNER, public_repos=len(self.rows))
        if path.startswith(f"orgs/{ORG}/repos?type=public&"):
            start = (int(path.rsplit("=", 1)[1]) - 1) * 100
            return self.rows[start:start+100]
        if path.endswith("/branches?per_page=1"):
            return []
        raise AssertionError(path)

    def read(self, url, method):
        self.calls.append(url)
        self.assertTrue(url.startswith(f"https://raw.githubusercontent.com/{ORG}/"))
        file = url.split("/main/")[1]
        if method == "HEAD":
            return file in ("paper.pdf", "Entry.lean")
        return {"README.md": "# A routing problem\n[Paper](paper.pdf) [Proof](Entry.lean)",
                "README.zh.md": "# 一个路径问题\n"}[file]

    def sync(self, read=None):
        projects.sync(ORG, self.profile, self.api, read or self.read)
        return (self.en.read_text(encoding="utf8"), self.zh.read_text(encoding="utf8"))

    def test_empty_no_forks_or_disabled(self):
        self.rows += [repo("unpublished", size=0), repo("copy", 3, fork=True),
                      repo("off", 4, disabled=True)]
        for page in self.sync():
            self.assertNotIn("<br>", page)
            self.assertNotIn("unpublished", page)
            self.assertNotIn("<details>", page)
        self.assertFalse(self.calls)

    def test_topic_priority_conflicts_and_default_classification(self):
        for tag in ["area-algorithms", "algorithms", "algorithm"]:
            self.assertEqual(areas.primary("CS", repo(topics=[tag])), "algorithms")
        self.assertEqual(areas.primary("CS", repo(topics=["area-algorithms", "networks"])), "algorithms")
        self.assertEqual(areas.primary("CS", repo(topics=["area-algorithms", "area-automata"])), "")
        self.assertEqual(areas.primary("CS", repo(topics=[]), "# An output-sensitive algorithm"), "algorithms")
        self.assertEqual(areas.primary("CS", repo(topics=[]), "", "# 数据结构"), "data-structures")

    def test_project_heading_precedes_a_long_description(self):
        row = repo(description="The full implementation with results and benchmarks.")
        self.assertEqual(projects.label(row, "en", "# An adaptive algorithm"), "An adaptive algorithm")
        self.assertEqual(projects.label(row, "en", "# README"), row["description"])
        self.assertEqual(projects.label(row, "zh", "# A title\n\n**哪些计算可以跳过？**"), "哪些计算可以跳过？")

    def test_real_links_language_cache_and_rename(self):
        self.rows.append(repo())
        first = self.sync()
        for page, label in zip(first, ("Project", "项目")):
            for icon in (label, "PDF", "Lean"):
                self.assertEqual(page.count(f'alt="{icon}"'), 1)
        self.assertIn("一个路径问题", first[1])
        self.assertIn("/blob/main/README.zh.md", first[1])
        self.assertNotIn("README.zh.md", first[0].split(projects.START)[1])
        self.assertIn("algorithms-en-xs.svg", first[0])
        self.calls.clear()
        self.assertEqual(first, self.sync())
        self.assertFalse(self.calls)
        self.rows[-1] = repo("renamed")
        renamed = self.sync(lambda u, m: None)
        self.assertIn("/renamed", renamed[0])
        self.assertNotIn("/demo", renamed[0])
        self.assertNotIn('alt="Lean"', renamed[1])
        self.assertNotIn('alt="PDF"', renamed[0])
        self.assertNotIn("/renamed/blob/main/README.zh.md", renamed[1])

    def test_untrusted_and_ambiguous_materials(self):
        for text in ["[a](../other.pdf)", "[a](https://example.org/book.pdf)",
                     "[a](%2E%2E/foo.lean)", "[a](one.pdf) [b](two.pdf)", "~~~\n[a](book.pdf)\n~~~"]:
            self.assertFalse(list(projects.materials(text)))
        self.assertEqual(dict(projects.materials("[PDF](./a.pdf) [Lean](Entry.lean#L1)")),
                         {"pdf": "a.pdf", "lean": "Entry.lean"})

    def test_partial_or_non_public_inventory_cannot_update(self):
        before = self.sync()
        for bad in [repo(private=True), repo(visibility="private"), repo(owner=dict(OWNER,id=1))]:
            self.rows = [repo(".github",1), bad]
            with self.assertRaises(ValueError):
                self.sync()
        self.rows = [repo(".github",1), repo("left"), repo("right")]
        with self.assertRaises(ValueError):
            self.sync()
        self.assertFalse(self.calls)
        self.assertEqual(before[0], self.en.read_text(encoding="utf8"))
        self.assertEqual(before[1], self.zh.read_text(encoding="utf8"))

    def test_failed_reads_and_bad_markers_fail_closed(self):
        self.rows.append(repo())
        before = self.en.read_bytes()
        def failing(*args):
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.sync(failing)
        self.zh.write_bytes(self.zh.read_bytes().replace(projects.START.encode(),b""))
        with self.assertRaises(ValueError):
            self.sync()
        self.assertEqual(before, self.en.read_bytes())

    def test_growing_directory(self):
        self.rows += [repo(f"demo-{i}",i+2) for i in range(101)]
        en, zh = self.sync()
        self.assertIn("Show 99 more", en)
        self.assertIn("展开其余 99 项", zh)
        self.assertEqual(en.count('alt="Project"'), 101)
        report = inventory.review(ORG, self.profile, self.rows[1:], date.today())
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["language_mismatches"], 0)
        self.assertEqual(report["eligible_public_projects"], 101)

    def test_unknowns_and_emerging_area(self):
        self.rows += [repo(f"fibre-braid-{i}", i+2, topics=[], description="Fibre braid storage") for i in range(4)]
        self.assertIn("Independent studies", self.sync()[0])
        self.rows.append(repo("fibre-braid-5",6,topics=[],description="Fibre braid storage"))
        en, zh = self.sync()
        self.assertIn('alt="Fibre braid"', en)
        self.assertIn("fibre-braid-zh", zh)

    def test_artwork_and_fallback(self):
        for k in [*areas.AREAS["CS"], "studies"]:
            images = plates.bundle(k)
            self.assertEqual(len(images), 8)
            for svg in images.values():
                self.assertTrue(ElementTree.fromstring(svg).tag.endswith("svg"))
        self.rows.append(repo())
        with patch.object(plates,"bundle",side_effect=ValueError):
            self.assertIn("### Algorithms", self.sync()[0])
        self.assertIn("algorithms-zh.svg", self.sync()[1])


if __name__ == "__main__":
    unittest.main()
