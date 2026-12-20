"""start: which docs there are, which of them are records, and why."""

import json
import os
import time
import unittest

from helpers import GardnerTestCase


class RecordRuleTests(GardnerTestCase):
    def living(self, *names):
        """The names that are not records after a start; each must be listed somewhere."""
        self.start()
        living, records = self.names("Living docs"), self.reasons()
        for name in names:
            self.assertIn(name, living + list(records))
        return [name for name in names if name in living]

    def test_a_date_in_the_path(self):
        dated = ["notes/2026-10-31-wiring.md", "notes/2026_10_31.md", "log/20261031/a.md", "2026-10-31/b.md",
                 "notes/31 October 2026.md", "notes/october-31-2026.md", "notes/10-31-2026.md", "notes/31.10.2026-x.md",
                 "posts/2026/10/31/a.md", "notes/2026-1-5-x.md"]
        undated = ["notes/wiring.md", "notes/2026-13-31.md", "notes/v1.2026.md", "notes/120261031.md",
                   "notes/2026-10.md", "docs/2026.1.5/a.md"]
        for name in dated + undated:
            self.write(name)
        self.assertEqual(self.living(*dated, *undated), undated)
        self.assertEqual(set(self.reasons().values()), {"date in the path"})

    def test_a_record_folder_above(self):
        folders = ["adr", "adrs", "archive", "decisions", "design-docs", "designs", "incidents", "plans",
                   "postmortems", "proposals", "research", "rfcs", "roadmap", "specs"]
        records = ["docs/%s/deep/a.md" % f for f in folders] + ["docs/ADR/b.md", "docs/design_docs/b.md"]
        others = ["docs/guides/a.md", "docs/plans.md", "docs/planning/a.md"]
        for name in records + others:
            self.write(name)
        self.assertEqual(self.living(*records, *others), others)
        self.assertEqual(self.reasons()["docs/plans/deep/a.md"], "folder plans")

    def test_a_changelog(self):
        records = ["CHANGELOG.md", "pkg/changelog.rst", "CHANGELOG-1.x.md", "CHANGES.txt", "HISTORY.md", "NEWS.md",
                   "RELEASE_NOTES.md", "release-notes/v2.md", "docs/ReleaseNotes.md"]
        others = ["docs/changing-themes.md", "docs/history-api.md", "docs/release.md"]
        for name in records + others:
            self.write(name)
        self.assertEqual(self.living(*records, *others), others)
        self.assertEqual(set(self.reasons().values()), {"changelog or release notes"})

    def test_a_dated_line_at_the_top(self):
        records = {"a.md": "# T\n\nStatus: approved, 2026-12-20\n",
                   "b.md": "# T\n\n- **Date:** 31 October 2026\n",
                   "c.md": "---\ntitle: T\ndate: 2026-10-31\n---\n# T\n",
                   "d.rst": "T\n=\n\n:Date: October 31, 2026\n",
                   "e.md": "x\n" * 19 + "Decided: 2026-10-31\n",
                   "e2.md": "# T\n\n**Found by:** a reviewer, 2026-10-31\n",
                   "e3.md": "+++\ntitle = \"T\"\ndate = 2026-10-31\n+++\n\n# T\n\nWe use Postgres.\n",
                   "e4.md": "+++\ndate=2026-10-31T10:00:00Z\n+++\n# T\n",
                   "e5.md": "\ufeffDate: 2026-10-31\n\n# T\n"}
        others = {"f.md": "# T\n\nStatus: approved\n",
                  "g.md": "---\nlast_updated: 2026-10-31\n---\n# T\n",
                  "h.md": "---\nupdated: 2026-10-31\nlast_reviewed: 2026-10-31\nlast-verified: 2026-10-31\n"
                          "Lastmod: 2026-10-31\n---\n# T\n",
                  "i.md": "x\n" * 20 + "Decided: 2026-10-31\n",
                  "j.md": "# T\n\nWe looked on 2026-10-31 and found this: nothing.\n",
                  "k.md": "# T\n\nSee https://example.com/2026-10-31\n",
                  "l.md": "# T\n\nDesign: [the plan](../plans/2026-10-31-search.md)\n",
                  "m.md": "# T\n\nStatus: see [the plan](../plans/2026-10-31-search.md)\n",
                  "n.md": "# T\n\nVPN: one provider, installed 2026-10-31\n",
                  "o.md": "+++\ntitle = \"T\"\nlastmod = 2026-10-31\n+++\n# T\n",
                  "p.md": "---\n# made by a tool\nupdated: 2026-10-31\n---\n# T\n",
                  "q.md": "# T\n\n```yaml\ncreated: 2026-10-31\n```\n",
                  "r.md": "# T\n\n**Last updated:** 2026-10-31\n\nRun make.\n"}
        for name, text in {**records, **others}.items():
            self.write(name, text)
        self.assertEqual(self.living(*records, *others), list(others))
        self.assertEqual(set(self.reasons().values()), {"dated line at the top"})
        self.assertEqual([line for line in self.listed("Dated sections in living docs") if line[0] in "ghopqr"], [])

    def test_folders_above_the_root_do_not_count(self):
        root = os.path.join(self.tmp, "2026-10-31", "plans", "node_modules", ".x", "repo")
        self.write("README.md", root=root)
        self.root = root
        self.assertEqual(self.living("README.md"), ["README.md"])

    def test_dated_sections_are_named_with_their_line(self):
        self.write("a.md", "# T\n\nfine\n\n## Findings 2026-10-31\n\nx\n\n### Sub\n\ny\n\n## Next\n\nSeen 1 May 2026.\n")
        self.write("b.md", "# T\n\n```\n2026-10-31\n```\n")
        self.start()
        self.assertEqual(self.listed("Dated sections in living docs"),
                         ['a.md:5  "Findings 2026-10-31"', 'a.md:13  "Next"'])


class ConfigTests(GardnerTestCase):
    def test_precedence(self):
        self.configure(living=["docs/plans/**", "x/*.md"], records=["docs/plans/kept.md", "bench/", "x/b.md"],
                       skip=["docs/plans/gone.md", "x/b.md"])
        for name in ("docs/plans/a.md", "docs/plans/deep/a.md", "docs/plans/kept.md", "docs/plans/gone.md",
                     "bench/deep/a.md", "x/b.md", "x/CHANGELOG.md", "x/y/CHANGELOG.md"):
            self.write(name)
        self.start()
        self.assertEqual(self.names("Living docs"), ["docs/plans/a.md", "docs/plans/deep/a.md", "x/CHANGELOG.md"])
        self.assertEqual(self.reasons(), {
            "docs/plans/kept.md": "records in .steward/doc-gardner.json",
            "bench/deep/a.md": "records in .steward/doc-gardner.json",
            "x/y/CHANGELOG.md": "changelog or release notes"})
        self.assertEqual(self.reasons("Left out"), {
            "docs/plans/gone.md": "skip in .steward/doc-gardner.json", "x/b.md": "skip in .steward/doc-gardner.json"})

    def test_a_date_in_a_file_name_does_not_lock_the_text_around_it(self):
        links = ["[plan](../plans/2026-10-31-search.md)", "`docs/2026-10-31.md`", "`2026-10-31_wiring.txt`",
                 "https://example.com/2026-10-31/post", "`log/2026-10-31/`", "report-2026-10-31.html",
                 "https://example.com/2026/10/31/post", "version 1.10.2", "10.31.20261", "release 2026.1.5"]
        dates = ["2026-10-31", "(2026-10-31)", "2026-10-31.", "On 2026-10-31. Then", "2026-10-31T10:00Z",
                 "2026-1-5", "2026/10/3", "2026/10/31", "2026.10.31", "10/31/2026", "31.10.2026", "1-2-2026.",
                 "2026-10-31/2026-11-02", "_2026-10-31_", "`2026-10-31`", "2026-10-31 - done",
                 "[plan](../plans/2026-10-31-search.md), checked 2026-11-02"]
        texts = ["## S%d\n\n%s\n\n" % (i, text) for i, text in enumerate(links + dates)]
        self.write("a.md", "# T\n\n" + "".join(texts) + "## 2026-10-31-wiring\n\nx\n")
        self.start()
        self.assertEqual([line.split('"')[1] for line in self.listed("Dated sections in living docs")],
                         ["S%d" % i for i in range(len(links), len(texts))] + ["2026-10-31-wiring"])

    def test_living_switches_the_dated_section_rule_off(self):
        self.configure(living=["a.md"])
        self.write("a.md", "# T\n\nSeen 2026-10-31: not yet.\n")
        self.start()
        self.assertEqual(self.listed("Dated sections in living docs"), [])
        self.edit("a.md", "not yet", "done")
        self.apply()
        self.assertEqual(self.read("a.md"), b"# T\n\nSeen 2026-10-31: done.\n")

    def test_the_lists_win_over_the_licence_rule(self):
        for name in ("a/notices.md", "b/notices.md", "c/notices.md"):
            self.write(name)
        self.configure(living=["a/*"], records=["b/*"])
        self.start()
        self.assertEqual((self.names("Living docs"), list(self.reasons()), self.names("Left out")),
                         (["a/notices.md"], ["b/notices.md"], ["c/notices.md"]))

    def test_patterns(self):
        names = ["a.md", "d/a.md", "d/e/a.md", "d/e/f/a.md", "d/[x].md", "d/x.md", "D/a.md"]
        for name in names:
            self.write(name)
        for pattern, hits in {
            "*.md": ["a.md"], "**": names, "**/a.md": ["a.md", "d/a.md", "d/e/a.md", "d/e/f/a.md", "D/a.md"],
            "d/**/a.md": ["d/a.md", "d/e/a.md", "d/e/f/a.md"], "d/*": ["d/a.md", "d/[x].md", "d/x.md"],
            "d/e/": ["d/e/a.md", "d/e/f/a.md"], "d/e/**": ["d/e/a.md", "d/e/f/a.md"], "d/e": [],
            "d/[x].md": ["d/[x].md"], "d/?.md": ["d/a.md", "d/x.md"], "?/**/f/*": ["d/e/f/a.md"],
        }.items():
            with self.subTest(pattern):
                self.configure(records=[pattern])
                self.start()
                self.assertEqual(sorted(self.reasons()), sorted(hits))

    def test_many_wildcards_stay_fast(self):
        self.write("/".join(["a"] * 40) + "/x.md")
        self.configure(records=["**/*/" * 12 + "none.md"])
        begin = time.monotonic()
        self.start()
        self.assertLess(time.monotonic() - begin, 1)
        self.assertEqual(self.reasons(), {})

    def test_an_invalid_file_stops_start_and_writes_nothing(self):
        self.write("a.md")
        for text, said in {
            '{"livng": []}': "livng", '{"living": "ab"}': "living", '{"records": [1]}': "records",
            '{"skip": ["a**/b"]}': "a**/b", '{"skip": ["/a"]}': "/a", '{"skip": ["../a"]}': "../a",
            '{"skip": [""]}': "skip", "[]": "object", "{": "JSON", b"\xff": "JSON",
        }.items():
            with self.subTest(text):
                self.write(".steward/doc-gardner.json", text)
                self.gardner("start", self.root, code=2)
                self.assertIn(said, self.err)
                self.assertIn(".steward/doc-gardner.json", self.err)
                self.assertEqual(os.listdir(os.path.join(self.root, ".steward")), ["doc-gardner.json"])


class DocTests(GardnerTestCase):
    def test_what_counts_as_a_doc(self):
        docs = ["AGENTS.md", "README", "a.MD", "a.adoc", "a.markdown", "a.mdx", "a.rst", "a.txt", "docs/licensing.md"]
        others = ["a.py", ".github/a.md", "x/.hidden/a.md", "node_modules/a.md", "x/vendor/a.md", "dist/a.md",
                  "build/a.md", "target/a.md", "venv/a.md", "env1/lib/a.md", "skills/one/SKILL.md",
                  "skills/one/references/deep/a.md", "requirements.md.bak"]
        licences = ["LICENSE.md", "x/LICENSE-MIT.txt", "COPYING.txt", "THIRD_PARTY_NOTICES.md"]
        for name in docs + others + licences:
            self.write(name)
        self.write("env1/pyvenv.cfg")
        for self.git in (True, False):
            self.start()
            self.assertEqual(self.names("Living docs"), sorted(set(docs) - {"README"}))
            self.assertEqual(self.reasons("Left out"), dict.fromkeys(licences, "licence"))
            os.path.isdir(self.root + "/.git") and os.rename(self.root + "/.git", self.tmp + "/git")

    def test_a_root_that_is_itself_a_skill(self):
        self.write("SKILL.md")
        self.write("README.md")
        self.start()
        self.assertEqual(self.names("Living docs"), ["README.md"])

    def test_large_binary_and_unreadable_docs_are_left_out_by_name(self):
        self.write("big.md", "x" * 1_000_001)
        self.write("fits.md", "x" * 1_000_000)
        self.write("utf16.txt", "2026-10-31".encode("utf-16"))
        os.chmod(self.write("closed.md"), 0)
        self.start()
        self.assertEqual(self.names("Living docs"), ["fits.md"])
        self.assertEqual(self.reasons("Left out"), {"big.md": "over 1 MB", "utf16.txt": "not plain text",
                                                    "closed.md": "cannot be read"})

    def test_git_lists_untracked_docs_and_not_ignored_ones(self):
        self.write("tracked.md")
        self.write("gone.md")
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "x")
        os.remove(self.root + "/gone.md")
        self.write("untracked.md")
        self.write("ignored.md")
        self.write(".gitignore", "ignored.md\n")
        self.start()
        self.assertEqual(self.names("Living docs"), ["tracked.md", "untracked.md"])

    def test_a_root_below_the_top_of_the_repo(self):
        self.write("top.md")
        self.write("pkg/a.md")
        self.run_git("add", ".")
        self.root += "/pkg"
        self.start()
        self.assertEqual(self.names("Living docs"), ["a.md"])

    def test_links_are_never_followed(self):
        outside = self.write("secret.md", root=self.tmp + "/outside")
        self.write("real/a.md")
        self.write("moved/b.md")
        self.run_git("add", ".")
        os.rename(self.root + "/moved", self.tmp + "/outside/moved")
        os.symlink(self.tmp + "/outside/moved", self.root + "/moved")
        os.symlink(outside, self.root + "/link.md")
        os.symlink("real", self.root + "/inner")
        for _ in range(2):
            self.start()
            self.assertEqual(self.names("Living docs"), ["real/a.md"])
            self.assertIn("Left out: none", self.out)
            os.path.isdir(self.root + "/.git") and os.rename(self.root + "/.git", self.tmp + "/git")

    def test_odd_names(self):
        names = [b"with space.md", b"new\nline.md", b"not-utf8-\xff.md", "umlaut-\u00fc.md".encode()]
        for name in names:
            with open(os.path.join(os.fsencode(self.root), name), "wb") as f:
                f.write(b"old\n")
        for lang in ("C", "C.UTF-8"):
            self.start(env=dict(self.env, LANG=lang, LC_ALL=lang))
            self.assertEqual(len(self.listed("Living docs")), 4, self.out)
            self.assertIn("with space.md", self.names("Living docs"))
            self.assertIn("umlaut-\u00fc.md", self.names("Living docs"))
        for name in names:
            with open(os.path.join(os.fsencode(self.new), name), "wb") as f:
                f.write(b"new\n")
        self.apply()
        self.assertEqual(len(self.listed("Written")), 4)
        for name in names:
            with open(os.path.join(os.fsencode(self.root), name), "rb") as f:
                self.assertEqual(f.read(), b"new\n")

    def test_long_lists_are_cut_and_kept_in_a_file(self):
        for n in range(201):
            self.write("docs/%03d.md" % n)
        self.start()
        lines = self.listed("Living docs")
        self.assertEqual((len(lines), lines[199]), (201, "docs/199.md"))
        self.assertIn("201", lines[200])
        with open(lines[200].split(": ")[1], encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines(), ["docs/%03d.md" % n for n in range(201)])


class BrokenLinkTests(GardnerTestCase):
    def broken(self, text, name="docs/a.md"):
        self.write(name, text)
        self.start()
        return [line.split("  ", 1) for line in self.listed("Broken links in living docs")]

    def test_links_to_a_missing_file_or_folder(self):
        self.assertEqual(self.broken("# T\r\n\r\n[a](gone.md) and ![b](../img/b%20c.png \"B\")\r\n"
                                     "[`c`](<my file.md>), [d](sub/#part), [e](x_(y).md?raw=1)\r\n\r\n[f]: ./f.md\r\n"
                                     "[g]: <g h.md>\r\n"), [
            ["docs/a.md:3", "gone.md"], ["docs/a.md:3", "../img/b%20c.png"], ["docs/a.md:4", "my file.md"],
            ["docs/a.md:4", "sub/#part"], ["docs/a.md:4", "x_(y).md?raw=1"], ["docs/a.md:6", "./f.md"],
            ["docs/a.md:7", "g h.md"]])

    def test_links_that_are_fine_or_that_the_script_cannot_judge(self):
        for name in ("docs/b c.md", "docs/sub/c.md", "img/x_(y).png", "LICENSE"):
            self.write(name)
        for text in ("[a](b%20c.md#part)", "[a](<b c.md>)", "[a](sub)", "[a](sub/c)", "[a](sub/c.html)",
                     "[a](../img/x_(y).png)", "[a](../LICENSE)", "[a](#part)", "[a]()", "[a](/docs/gone)",
                     "[a](https://example.com/gone.md)", "[a](mailto:a@example.com)", "[a](../../issues)",
                     "[a]({{ url }})", "[a]($HOME/gone.md)", "`[a](gone.md)`", "```\n[a](gone.md)\n```",
                     "[^1]: gone.md", "x [a] (gone.md)", "\\[a\\](gone.md)", "``[a](gone.md)``",
                     "[a](%2Fgone)", "[a]: <b c.md>"):
            with self.subTest(text):
                self.assertEqual(self.broken("# T\n\n%s\n" % text), [])

    def test_only_text_that_may_be_corrected(self):
        self.write("CHANGELOG.md", "[a](gone.md)\n")
        text = "# T\n\n[a](gone.md)\n\n## 2026-10-31\n\n[b](gone.md)\n\n## U\n\n[c](gone.md)\n"
        self.assertEqual([place for place, _ in self.broken(text)], ["docs/a.md:3", "docs/a.md:11"])
        self.configure(living=["docs/*"])
        self.assertEqual([place for place, _ in self.broken(text)], ["docs/a.md:3", "docs/a.md:7", "docs/a.md:11"])

    def test_text_that_is_made_to_be_slow(self):
        begin = time.monotonic()
        self.broken("".join(part * 30_000 + "\n\n" for part in ("](", "](x(a", "`", "[", "]( ", "](<a")))
        self.assertLess(time.monotonic() - begin, 3)


class ScopeTests(GardnerTestCase):
    def test_changed_files(self):
        self.write("a.py")
        self.write("pkg/a.py")
        self.write("pkg/b.py")
        self.start("--changed", "a.py", "b.py", "gone/c.py", self.root + "/pkg/b.py", "../README.md",
                   cwd=self.root + "/pkg")
        self.assertEqual(self.listed("Changed files"),
                         ["README.md  not on disk", "a.py", "gone/c.py  not on disk", "pkg/b.py"])
        self.gardner("start", self.root, "--changed", "/etc/passwd", code=2)
        self.assertIn("/etc/passwd", self.err)
        self.gardner("start", self.root, "--changed", code=2)

    def test_without_changed_files_the_scope_is_everything(self):
        self.start()
        self.assertIn("Scope: the whole repo", self.out)


class NoGitTests(GardnerTestCase):
    git = False

    def test_the_folder_is_walked(self):
        self.write("a.md")
        self.write("docs/plans/a.md")
        self.start()
        self.assertEqual(self.names("Living docs"), ["a.md"])
        self.assertEqual(self.names("Records"), ["docs/plans/a.md"])
        self.assertIn("Scope: the whole folder", self.out)

    def test_a_folder_that_git_ignores(self):
        self.run_git("init", "-q")
        self.write(".gitignore", "out/\n")
        self.write("out/a.md")
        self.root = os.path.join(self.root, "out")
        self.start()
        self.assertEqual(self.names("Living docs"), ["a.md"])

    def test_a_git_hook_of_another_repo(self):
        other = os.path.join(self.tmp, "other")
        os.mkdir(other)
        self.write("a.md")
        self.run_git("init", "-q", other)
        self.start(env={**self.env, "GIT_DIR": os.path.join(other, ".git"), "GIT_WORK_TREE": other})
        self.assertEqual(self.names("Living docs"), ["a.md"])

    def test_git_that_fails_or_is_missing(self):
        self.write(".git", "gitdir: /nowhere\n")
        self.write("a.md")
        self.start()
        self.assertEqual(self.names("Living docs"), ["a.md"])
        self.start(env=dict(self.env, PATH=self.tmp))
        self.assertEqual(self.names("Living docs"), ["a.md"])


class RunFolderTests(GardnerTestCase):
    def test_the_run_folder(self):
        self.write("docs/a.md", "a\n")
        self.write("docs/plans/p.md")
        self.start()
        self.assertTrue(self.run_dir.startswith(self.root + "/.steward/doc-gardner/"))
        self.assertEqual(self.read(".gitignore", self.run_dir), b"*\n")
        self.assertEqual((self.read("docs/a.md", self.new), self.read("old/docs/a.md", self.run_dir)), (b"a\n", b"a\n"))
        self.assertFalse(os.path.exists(self.new + "/docs/plans"))

    def test_old_runs_are_removed(self):
        self.write("a.md")
        self.start()
        old = self.run_dir
        self.start()
        recent = self.run_dir
        mine = os.path.dirname(old) + "/my-notes"
        os.mkdir(mine)
        for days, path in ((8, old), (6, recent), (8, mine)):
            os.utime(path, (time.time() - days * 86400,) * 2)
        self.start()
        self.assertEqual([os.path.exists(p) for p in (old, recent, mine)], [False, True, True])

    def test_links_in_place_of_the_folders_are_refused(self):
        self.write("a.md")
        away = self.tmp + "/away"
        os.mkdir(away)
        os.symlink(away, self.root + "/.steward")
        self.gardner("start", self.root, code=2)
        self.assertIn("link", self.err)
        os.remove(self.root + "/.steward")
        os.mkdir(self.root + "/.steward")
        os.symlink(away, self.root + "/.steward/doc-gardner")
        self.gardner("start", self.root, code=2)
        os.remove(self.root + "/.steward/doc-gardner")
        os.symlink(self.write("c.json", json.dumps({}), root=away), self.root + "/.steward/doc-gardner.json")
        self.gardner("start", self.root, code=2)
        self.assertEqual(os.listdir(away), ["c.json"])

    def test_wrong_use(self):
        for args in ((), ("start",), ("start", self.tmp + "/none"), ("stop", self.root), ("apply", self.root)):
            with self.subTest(args):
                self.gardner(*args, code=2)


if __name__ == "__main__":
    unittest.main()
