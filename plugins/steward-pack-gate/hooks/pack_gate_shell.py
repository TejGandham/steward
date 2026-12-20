"""Reading a shell command without running it: which commands it holds, which
paths it names, and whether it runs one of the gate file's `before` commands.

Stdlib only, python3.9+.
"""

import os
import re
import shlex
from collections import namedtuple

# words: the command and its arguments. targets: files named by redirects.
Command = namedtuple("Command", "words targets")

_ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*\+?=")
_KEYWORDS = {"if", "then", "else", "elif", "while", "until", "do", "!", "{"}
# Commands that only run another command, with their options that take a value.
_WRAPPERS = {
    "env": {"-u", "--unset", "-C", "--chdir"},
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t"},
    "time": {"-f", "-o"},
    "bash": {"-o", "-O"},
    "sh": {"-o"},
    "command": set(),
    "exec": {"-a"},
    "nohup": set(),
}
_GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


class Unfinished(ValueError):
    """A quote is never closed."""


def parse(text):
    """The commands in a shell call, in order. Here-document bodies and
    comments are left out."""
    commands, words, targets, heredocs = [], [], [], []
    word = None       # the word being read, or None between words
    expecting = None  # what the next word is: a redirect "target" or a "heredoc" end
    i, size = 0, len(text)

    def end_word():
        nonlocal word, expecting
        if word is None:
            return
        if expecting is None:
            words.append(word)
        elif expecting == "target":
            targets.append(word)
        else:
            heredocs.append((word, expecting == "heredoc-tabs"))
        word = expecting = None

    def end_command():
        nonlocal words, targets, expecting
        end_word()
        expecting = None
        if words or targets:
            commands.append(Command(words, targets))
            words, targets = [], []

    while i < size:
        c = text[i]
        if text.startswith("\\\n", i):
            i += 2
        elif c == "\\":
            word = (word or "") + text[i + 1:i + 2]
            i += 2
        elif c == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise Unfinished
            word = (word or "") + text[i + 1:end]
            i = end + 1
        elif c == '"' or text.startswith("$'", i):
            quote = "'" if c == "$" else '"'
            i += 2 if c == "$" else 1
            part = ""
            while i < size and text[i] != quote:
                if text[i] == "\\":
                    i += 1
                    part += "" if text[i:i + 1] == "\n" else text[i:i + 1]
                else:
                    part += text[i]
                i += 1
            if i >= size:
                raise Unfinished
            word = (word or "") + part
            i += 1
        elif text.startswith("$((", i) or (word is None and text.startswith("((", i)):
            end = _end_of_arithmetic(text, i)
            if end is None:
                word = (word or "") + c
                i += 1
                if c == "(":
                    word = None
                    end_command()
            else:
                word = (word or "") + text[i:end]
                i = end
        elif c == "#" and word is None:
            end = text.find("\n", i)
            i = size if end < 0 else end
        elif c == "\n":
            end_command()
            i += 1
            for end_line, tabs in heredocs:
                i = _skip_heredoc(text, i, end_line, tabs)
            heredocs = []
        elif c in "<>" or text.startswith("&>", i):
            if word is not None and word.isdigit():
                word = None  # a file descriptor number
            end_word()
            match = re.compile(r"<<<|<<-?|&>>?|[<>][>&|]?").match(text, i)
            expecting = {"<<": "heredoc", "<<-": "heredoc-tabs"}.get(match.group(0), "target")
            i = match.end()
        elif c in ";&|()`":
            end_command()
            i += 1
        elif c.isspace():
            end_word()
            i += 1
        else:
            word = (word or "") + c
            i += 1
    end_command()
    return commands


def _end_of_arithmetic(text, start):
    """Where `$((...))` or `((...))` ends, or None when it is not one."""
    depth = 0
    for i in range(text.index("(", start), len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i + 1 if text[i - 1] == ")" else None
    return None


def _skip_heredoc(text, i, end_line, tabs):
    while i < len(text):
        end = text.find("\n", i)
        end = len(text) if end < 0 else end
        line = text[i:end]
        i = end + 1
        if (line.lstrip("\t") if tabs else line) == end_line:
            break
    return min(i, len(text))


def _bare(words):
    """The command itself, without what may stand in front of it."""
    i = 0
    while i < len(words):
        options = _WRAPPERS.get(os.path.basename(words[i]))
        if words[i] in _KEYWORDS or _ASSIGNMENT_RE.match(words[i]):
            i += 1
        elif options is not None:
            i = _skip_options(words, i + 1, options)
        else:
            break
    words = words[i:]
    if words and os.path.basename(words[0]) == "git":
        words = ["git"] + words[_skip_options(words, 1, _GIT_OPTIONS_WITH_VALUE):]
    return words


def _skip_options(words, i, with_value):
    while i < len(words) and len(words[i]) > 1 and words[i].startswith("-"):
        i += 2 if words[i] in with_value else 1
    return i


def _cd_folder(words):
    """The folder a `cd` goes to, "" when it cannot be told, or None when the
    command is not a `cd`."""
    if not words or words[0] != "cd":
        return None
    return next((w for w in words[1:] if not w.startswith("-")), "")


def resolve(folder, path):
    return os.path.join(folder, os.path.expanduser(path))


def folders_and_paths(commands, cwd):
    """Every folder the call moves to, and every path it may name."""
    folders, paths, here = [cwd], [], cwd
    for words, targets in commands:
        target = _cd_folder(_bare(words))
        if target:
            here = resolve(here, target)
            folders.append(here)
        for word in words + targets:
            for part in {word, word.partition("=")[2]}:
                for folder in {cwd, here}:
                    path = resolve(folder, part)
                    # A plain word is a path only when there is such a file.
                    if part and ("/" in part or part.startswith(("~", "..")) or os.path.lexists(path)):
                        paths.append(path)
    return folders, paths


def find_before(text, names, root, cwd):
    """"alone" when the call runs one of the named commands with at most a
    `cd` in front, "combined" when something else runs first, else None."""
    if not names:
        return None
    try:
        commands = parse(text)
    except Unfinished:
        return "combined" if any(name in text for name in names) else None
    wanted = []
    for name in names:
        try:
            wanted.append(_bare(shlex.split(name)) or name.split())
        except ValueError:
            wanted.append(name.split())
    found, only_cd, here = None, True, cwd
    for words, _ in commands:
        words = _bare(words)
        if any(_is_command(words, name, root, here) for name in wanted):
            if not only_cd:
                return "combined"
            found = "alone"
        target = _cd_folder(words)
        only_cd = only_cd and target is not None
        here = resolve(here, target) if target else here
    return found


def _is_command(words, name, root, here):
    if len(words) < len(name) or words[1:len(name)] != name[1:]:
        return False
    word, wanted = words[0], name[0]
    if "/" not in wanted:
        return os.path.basename(word) == wanted
    if os.path.normpath(word) == os.path.normpath(wanted):
        return True
    return "/" in word and os.path.realpath(resolve(here, word)) == os.path.realpath(resolve(root, wanted))
