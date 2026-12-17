#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""Show what ACE Music V1 Flash's language model receives for a prompt, using the repo's own code at the installed app's version."""

import argparse
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path
from typing import NoReturn

# The app refuses a description plus lyrics longer than this, before headings are added (acemusic/options.py).
APP_LIMIT = 4096
APP_CLI = Path("/Applications/ACE Music.app/Contents/MacOS/acemusic")
CONTRACT = "acemusic/lm/contract.py"
TIMEOUT = 30  # seconds; both commands are local, so this only stops a hung process blocking the check
# Names that say where a section is but not how it sounds. Tags such as [Piano fades out] describe themselves.
PLAIN_SECTION = re.compile(
    r"(intro|verse|pre-?chorus|chorus|post-?chorus|final chorus|bridge|breakdown|interlude|instrumental break|hook|drop|build|outro)(\s*\d+)?",
    re.IGNORECASE,
)


def fail(message: str) -> NoReturn:
    """Exit 2, so that a failed check is never read as a prompt with problems (exit 1)."""
    print(message, file=sys.stderr)
    sys.exit(2)


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeDecodeError) as error:
        fail(f"Could not read {path} as UTF-8 text: {error}")


def git(repo: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def app_version() -> str | None:
    """The version of the ACE Music app, or of an acemusic CLI on PATH, so the check uses the code that makes the songs."""
    cli = str(APP_CLI) if APP_CLI.is_file() else shutil.which("acemusic")
    if not cli:
        return None
    try:
        output = subprocess.run([cli, "--version"], capture_output=True, text=True, timeout=TIMEOUT, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"\b(\d+\.\d+\.\d+)\b", output)
    return found.group(1) if found else None


def pick_ref(repo: Path) -> str:
    version = app_version()
    if version is None:
        return "HEAD"
    tag = f"v{version}"
    if git(repo, "rev-parse", "--verify", "-q", f"{tag}^{{commit}}") is not None:
        return tag
    print(f"NOTE: the app is {version} but {tag} isn't in the clone, so this checks HEAD. Fetch it: git -C '{repo}' fetch --depth 1 origin tag {tag}")
    return "HEAD"


def load_contract(repo: Path, ref: str):
    # Only this one file of pure functions runs, not the acemusic package. Read from git so the working tree's checkout doesn't matter.
    name = f"{ref}:{CONTRACT}"
    source = git(repo, "show", name)
    if source is None:
        fail(f"Could not read {name} in {repo}. Clone or pull the repo first, or pass --repo.")
    module = types.ModuleType("ace_contract")
    module.__file__ = name
    sys.modules[module.__name__] = module
    exec(compile(source, name, "exec"), module.__dict__)  # noqa: S102 - the upstream file this check exists to run
    for function in ("prepare_user_prompt", "is_instrumental_lyric"):
        if not hasattr(module, function):
            fail(f"{name} no longer has {function}. Read that file and check the prompt by hand.")
    return module


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, epilog="Exit codes: 0 OK, 1 problems found, 2 could not check.")
    parser.add_argument("--description-file", type=Path, required=True, help="UTF-8 file with only the description")
    parser.add_argument("--lyrics-file", type=Path, help="UTF-8 file with only the lyrics; omit for an instrumental")
    parser.add_argument("--repo", type=Path, default=Path.home() / "git" / "ACE-Music-V1-Flash", help="repo clone (default: %(default)s)")
    parser.add_argument("--show", action="store_true", help="also print the description and lyrics as the model receives them")
    args = parser.parse_args()

    repo = args.repo.expanduser()
    if git(repo, "rev-parse", "--git-dir") is None:
        fail(f"No git clone at {repo}. Clone the repo first, or pass --repo.")
    ref = pick_ref(repo)
    contract = load_contract(repo, ref)
    description = read(args.description_file)
    if not description:
        fail("The description is empty. The model requires one.")
    raw = read(args.lyrics_file) if args.lyrics_file else ""
    lyrics = "\n".join(line.strip() for line in raw.splitlines())
    tags = [tag for tag in re.findall(r"^\[([^\]]+)\]$", lyrics, re.MULTILINE) if tag.strip().lower() not in ("instrumental", "*")]
    instrumental = contract.is_instrumental_lyric(lyrics)
    prompt = contract.prepare_user_prompt(description, lyrics)

    print(f"Checked with {ref}. Description {len(description)} + lyrics {len(lyrics)} characters; the model receives {len(prompt)} with headings")
    problems = 0

    if len(description) + len(raw) > APP_LIMIT:
        problems += 1
        print(f"TOO LONG: the app and HTTP API refuse more than {APP_LIMIT} characters. ComfyUI cuts the lyrics instead.")

    lost = ""
    if not instrumental:
        received = prompt.partition("\n# Lyric\n")[2]
        lost = lyrics[len(received) :]
    if lost:
        problems += 1
        print(f"CUT: the last {len(lost)} characters of the lyrics are dropped: {lost[-200:]!r}")

    if instrumental:
        print("Instrumental: the model receives [Instrumental] as the lyrics")
        if tags:
            print(f"  It does not see these {len(tags)} tags, so put the section order in the description: {', '.join(tags)}")

    bare = [tag for tag in tags if PLAIN_SECTION.fullmatch(tag.strip())]
    if bare:
        problems += 1
        print(f"NO NOTE: tags without an arrangement note: {', '.join(bare)}")

    shared = re.findall(r"^\[[^\]]*\].+$", lyrics, re.MULTILINE)
    if shared:
        print(f"CHECK: section tags need a line of their own: {' | '.join(shared)}")

    aside = re.findall(r"^\([^)]*\)$", lyrics, re.MULTILINE)
    if aside:
        print(f"CHECK: these lines will be sung, so none may be a stage direction: {' '.join(aside)}")

    print(f"{problems} problem(s) to fix" if problems else "OK")
    if args.show:
        print("\n" + prompt)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
