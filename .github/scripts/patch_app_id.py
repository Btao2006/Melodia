#!/usr/bin/env python3
"""Patch Melodia Android applicationId and in-app update repo at CI build time."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

APP_ID_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")


def patch_build_gradle(repo_dir: Path, app_id: str) -> None:
    gradle_file = repo_dir / "app" / "build.gradle.kts"
    if not gradle_file.is_file():
        raise FileNotFoundError(f"Missing {gradle_file}")

    original = gradle_file.read_text(encoding="utf-8")

    # 1) Standard single-line assignment: applicationId = "com.lin0721.linmusic"
    single_re = re.compile(r'^([ \t]*applicationId\s*=\s*)"[^"]+"', re.MULTILINE)
    patched, count = single_re.subn(rf'\1"{app_id}"', original, count=1)

    if count == 0:
        # 2) Fallback: multi-line expression in defaultConfig (e.g. findProperty ?: "com.lin0721.linmusic")
        multi_re = re.compile(
            r'^([ \t]*applicationId\s*=.*?)(?=^[ \t]*minSdk\s*=)',
            re.MULTILINE | re.DOTALL,
        )
        m = multi_re.search(original)
        if not m:
            raise RuntimeError(f"Could not find applicationId assignment in {gradle_file}")
        indent = re.match(r"^[ \t]*", m.group(1)).group(0)
        patched = (
            original[: m.start()]
            + f'{indent}applicationId = "{app_id}"\n'
            + original[m.end() :]
        )

    if f'applicationId = "{app_id}"' not in patched:
        raise RuntimeError("applicationId patch verification failed")

    gradle_file.write_text(patched, encoding="utf-8", newline="\n")
    print(f"[patch] app/build.gradle.kts: applicationId -> {app_id}")


def patch_update_repository(repo_dir: Path, fork_repo: str) -> None:
    if not fork_repo or "/" not in fork_repo:
        return
    owner, repo = fork_repo.split("/", 1)
    update_file = (
        repo_dir
        / "shared"
        / "src"
        / "commonMain"
        / "kotlin"
        / "com"
        / "lin0721"
        / "linmusic"
        / "core"
        / "update"
        / "data"
        / "UpdateRepository.kt"
    )
    if not update_file.is_file():
        print(f"::warning::UpdateRepository.kt not found at {update_file}; skipping in-app updater redirect")
        return

    original = update_file.read_text(encoding="utf-8")
    patched = original
    owner_re = re.compile(r'^([ \t]*private const val GITHUB_OWNER\s*=\s*)"[^"]+"', re.MULTILINE)
    repo_re = re.compile(r'^([ \t]*private const val GITHUB_REPO\s*=\s*)"[^"]+"', re.MULTILINE)

    patched, c1 = owner_re.subn(rf'\1"{owner}"', patched, count=1)
    patched, c2 = repo_re.subn(rf'\1"{repo}"', patched, count=1)

    if c1 == 1 and c2 == 1:
        update_file.write_text(patched, encoding="utf-8", newline="\n")
        print(f"[patch] UpdateRepository.kt: update source -> {owner}/{repo}")
    else:
        print(
            f"::warning::Could not match GITHUB_OWNER/GITHUB_REPO in UpdateRepository.kt "
            f"(matched owner={c1}, repo={c2}); skipping in-app updater redirect"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Patch Melodia applicationId for custom package builds")
    parser.add_argument("--repo-dir", required=True, help="Path to upstream Melodia checkout")
    parser.add_argument("--app-id", required=True, help="Target Android applicationId")
    parser.add_argument("--fork-repo", default="", help="Fork repository (owner/repo) for in-app update checks")
    args = parser.parse_args()

    app_id = args.app_id.strip()
    if not APP_ID_RE.match(app_id):
        print(f"::error::Invalid Android applicationId: {app_id!r}", file=sys.stderr)
        return 1

    repo_dir = Path(args.repo_dir).resolve()
    patch_build_gradle(repo_dir, app_id)
    patch_update_repository(repo_dir, args.fork_repo.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
