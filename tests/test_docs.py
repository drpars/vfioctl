"""The documents name commands; this checks the commands still exist.

WHY THIS TEST EXISTS. On 2026-12-03 the README was cut down to a front page
and the step-by-step walkthrough moved to docs/KURULUM.md. The README kept a
ten-step short path that names the same commands the guide explains, so the
same fact now lives in two places. Nothing ties them together: a flag renamed
in the parser, or a step renumbered in the guide, leaves one of the two
describing a tool that no longer exists -- and a document cannot fail, it just
reads well and is wrong.

WHAT IS CHECKED, AND AGAINST WHAT.
  * Every `vfioctl ...` command line in README.md and docs/KURULUM.md (fenced
    blocks and inline code), plus the first column of the README's command
    table, is walked through `vfioctl schema` -- the JSON the parsers
    themselves produce. A subcommand or flag the parser does not have fails.
    The schema is the source because it is read from the live argparse tree;
    a hand-kept list here would be a third copy of the same fact.
  * The short path's step numbers equal the guide's `### N.` headings (step 0,
    "what you need before you start", has no command and is not in the table).
  * Every relative link in README.md and docs/*.md points at a file that
    exists, and a `#fragment` into a Markdown file names a heading in it. The
    split re-rooted eleven links by hand; this is what would have caught a
    missed one.

WHAT IS NOT CHECKED. Values (`win11-nvme`, a PCI address) are not validated --
they are the reader's choice. Placeholders (`<adres>`, `…`) stop the walk:
what follows them cannot be read. Command fragments in prose that do not start
with `vfioctl` or a top-level command name (`setup --start`) are not parsed;
guessing their parent would be a check that passes by construction.

Run from the repository root: `python3 -m unittest discover -s tests`.
"""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
GUIDE = ROOT / "docs" / "KURULUM.md"

# Tokens that end a command inside a shell line.
_SHELL_STOP = {";", "&&", "||", "|", "#", ")", ">", "2>&1", ">/dev/null"}
_PLACEHOLDER = re.compile(r"^(<.*>?|…|\.\.\.|\$.*)$")


def _schema():
    out = subprocess.run(
        [sys.executable, str(ROOT / "vfioctl"), "schema"],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)["parser"]


def _option(parser, flag):
    for opt in parser["options"]:
        if flag in opt["flags"]:
            return opt
    return None


def walk(tree, tokens):
    """Return None if `vfioctl <tokens>` parses as far as it can be read,
    else a sentence naming the first thing the parser does not have."""
    parser, path, i = tree, ["vfioctl"], 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in _SHELL_STOP or tok.startswith("#"):
            return None
        if _PLACEHOLDER.match(tok):
            return None
        if tok.startswith("-"):
            flag = tok.split("=", 1)[0]
            if flag in ("-h", "--help"):
                return None
            opt = _option(parser, flag)
            if opt is None:
                return f"`{' '.join(path)}` has no option {flag}"
            if opt["kind"] == "value" and "=" not in tok:
                i += 1  # the value is the reader's, not checked
            i += 1
            continue
        commands = parser["commands"]
        if commands:
            if tok not in commands:
                return f"`{' '.join(path)}` has no subcommand {tok!r}"
            parser = commands[tok]
            path.append(tok)
            i += 1
            continue
        if not parser["positionals"]:
            return f"`{' '.join(path)}` takes no argument, got {tok!r}"
        i += 1
    return None


def _code_texts(text):
    """Fenced block lines (with `\\` continuations joined) and inline spans."""
    texts, fenced, buf = [], False, ""
    for line in text.splitlines():
        if line.lstrip().lstrip(">").lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            body = line.lstrip().lstrip(">").strip()
            if body.endswith("\\"):
                buf += body[:-1] + " "
                continue
            texts.append(buf + body)
            buf = ""
        else:
            texts.extend(re.findall(r"`([^`]+)`", line))
    return texts


def command_lines(text, top_level):
    """Token lists following `vfioctl`, or starting with a top-level command."""
    found = []
    for code in _code_texts(text):
        # `install [--check]`: brackets mark an optional part, not a token.
        code = re.sub(r"\[(-[^\]\s]+)\]", r"\1", code)
        tokens = code.replace("(", " ( ").replace(";", " ; ").split()
        for i, tok in enumerate(tokens):
            if tok in ("vfioctl", "./vfioctl") and i + 1 < len(tokens):
                found.append((code, tokens[i + 1:]))
        if tokens and tokens[0] in top_level and len(tokens) > 1:
            found.append((code, tokens))
    return found


def table_commands(text):
    """First column of the README's command table, as token lists."""
    rows, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Komutlar"
            continue
        if not inside or not line.startswith("| `"):
            continue
        cell = line.split("|")[1]
        spans = re.findall(r"`([^`]+)`", cell)
        parent = spans[0].split()[0]
        for n, span in enumerate(spans):
            tokens = span.replace("[", " ").replace("]", " ").split()
            if n > 0 and tokens[0] != parent:
                tokens = [parent] + tokens  # `guest status` / `screenshot`
            rows.append((line.strip(), tokens))
    return rows


def _slug(heading):
    """GitHub's anchor for a heading: lower case, punctuation dropped,
    spaces to hyphens (each space separately, so " — " becomes "--")."""
    text = heading.strip().lower().replace("`", "")
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def _anchors(path):
    return {
        _slug(m.group(1))
        for m in re.finditer(r"^#+\s+(.*)$", path.read_text(), re.M)
    }


class CommandsExist(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = _schema()
        cls.top = set(cls.tree["commands"])

    def test_schema_is_the_tree_we_walk(self):
        # If schema stopped listing commands, every walk below would fail on
        # the first token and the message would point at the documents.
        self.assertIn("guest", self.top)
        self.assertIn("build", self.tree["commands"]["guest"]["commands"])

    def _check(self, path, pairs):
        self.assertTrue(pairs, f"{path.name}: no command found -- extractor broke")
        for source, tokens in pairs:
            with self.subTest(doc=path.name, line=source):
                self.assertIsNone(walk(self.tree, tokens))

    def test_readme_commands(self):
        self._check(README, command_lines(README.read_text(), self.top))

    def test_readme_command_table(self):
        self._check(README, table_commands(README.read_text()))

    def test_guide_commands(self):
        self._check(GUIDE, command_lines(GUIDE.read_text(), self.top))


class ShortPathMatchesGuide(unittest.TestCase):
    def test_step_numbers(self):
        readme = README.read_text()
        section = readme.split("## Kısa yol", 1)[1].split("\n## ", 1)[0]
        short = {int(n) for n in re.findall(r"^\| (\d+) \|", section, re.M)}
        guide = {
            int(n) for n in re.findall(r"^### (\d+)\. ", GUIDE.read_text(), re.M)
        }
        self.assertTrue(short, "short-path table not found in README")
        self.assertEqual(short, guide - {0})


class LinksResolve(unittest.TestCase):
    def test_relative_links(self):
        docs = [README, *sorted((ROOT / "docs").glob("*.md"))]
        for doc in docs:
            for target in re.findall(r"\]\(([^)\s]+)\)", doc.read_text()):
                if re.match(r"^[a-z]+:", target):
                    continue  # https:, mailto:
                file_part, _, fragment = target.partition("#")
                dest = (doc.parent / file_part).resolve() if file_part else doc
                with self.subTest(doc=doc.name, link=target):
                    self.assertTrue(dest.exists(), f"{dest} does not exist")
                    if fragment and dest.suffix == ".md":
                        self.assertIn(fragment, _anchors(dest))


if __name__ == "__main__":
    unittest.main()
