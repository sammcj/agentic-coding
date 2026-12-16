#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""Show what ACE Music V1 Flash's language model receives for a prompt, using the cloned repo's own code."""

import argparse
import importlib.util
import re
import sys
from pathlib import Path
from typing import NoReturn

# The app refuses a description plus lyrics longer than this, before headings are added (acemusic/options.py).
APP_LIMIT = 4096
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


def load_contract(repo: Path):
    # Loaded by path so that only this one file of pure functions runs, not the acemusic package.
    path = repo / "acemusic" / "lm" / "contract.py"
    if not path.is_file():
        fail(f"Not found: {path}. Clone or pull the repo first, or pass --repo.")
    sys.dont_write_bytecode = True  # keeps __pycache__ out of the clone
    spec = importlib.util.spec_from_file_location("ace_contract", path)
    if spec is None or spec.loader is None:
        fail(f"Could not load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("prepare_user_prompt", "is_instrumental_lyric"):
        if not hasattr(module, name):
            fail(f"{path} no longer has {name}. Read that file and check the prompt by hand.")
    return module


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, epilog="Exit codes: 0 OK, 1 problems found, 2 could not check.")
    parser.add_argument("--description-file", type=Path, required=True, help="UTF-8 file with only the description")
    parser.add_argument("--lyrics-file", type=Path, help="UTF-8 file with only the lyrics; omit for an instrumental")
    parser.add_argument("--repo", type=Path, default=Path.home() / "git" / "ACE-Music-V1-Flash", help="repo clone (default: %(default)s)")
    parser.add_argument("--show", action="store_true", help="also print the description and lyrics as the model receives them")
    args = parser.parse_args()

    contract = load_contract(args.repo.expanduser())
    description = read(args.description_file)
    if not description:
        fail("The description is empty. The model requires one.")
    raw = read(args.lyrics_file) if args.lyrics_file else ""
    lyrics = "\n".join(line.strip() for line in raw.splitlines())
    tags = [tag for tag in re.findall(r"^\[([^\]]+)\]$", lyrics, re.MULTILINE) if tag.strip().lower() not in ("instrumental", "*")]
    instrumental = contract.is_instrumental_lyric(lyrics)
    prompt = contract.prepare_user_prompt(description, lyrics)

    print(f"Description {len(description)} + lyrics {len(lyrics)} characters; the model receives {len(prompt)} with headings")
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
