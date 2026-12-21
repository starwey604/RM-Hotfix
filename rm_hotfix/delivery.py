"""Publish a validated, append-only batch from a disposable checkout of main."""

import os
import re
import shlex
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import agent, answers, events, supplements
from .coverage import coverage
from .fetch_bbs import compile_book
from .layout import BASE, bbs_pins
from .publish import DATA, ROOT, compile_data, read, validate_change
from .statistics import statistics
from .updates import artifacts

REPO = "starwey604/RM-Hotfix.git"
REMOTE = "ssh://git@ssh.github.com:443/" + REPO
# https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints
HOST = "[ssh.github.com]:443 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl\n"
ALLOWED = re.compile(
    r"data/(?:(?:coverage|pending|doubts)/2027|changes/2027/qa-[0-9]+|"
    r"events/2027/2027-qa-[0-9]+-rev1|supplements/2027/[A-Za-z0-9_.-]+)\.json"
)


def validate(data, books, index):
    index["coverage"] = coverage(data, index)
    questions = answers.doubts(data, index)
    answers.pending_reviews(data, index)
    answers.diagrams(data, index, questions)
    supplements.compile_notes(books, index, data / "supplements/2027")
    updates, _ = artifacts(data, books, index)
    statistics(data, books, updates)


def add_notes(data, books, index, added, write):
    for key, packet in supplements.packets(books, index):
        fresh = {ref: u for ref, u in packet["units"].items() if u["source"] in added}
        if not fresh:
            continue
        path = data / "supplements/2027" / (key + ".json")
        doc = read(path) if path.exists() else {"notes": [], "omitted": []}
        if not path.exists():
            for ref in packet["units"].keys() - fresh.keys():
                doc["omitted"].append({"ref": ref, "reason": "此前未整理阅读版补充"})
        for ref, unit in fresh.items():
            note = added[unit["source"]]["notes"].get(ref.split(".")[1])
            if note:
                same = next(
                    (
                        n
                        for n in doc["notes"]
                        if n["text"] == note["text"] and n["tone"] == note["tone"]
                    ),
                    None,
                )
                if same:
                    same["refs"].append(ref)
                else:
                    doc["notes"].append(dict(note, refs=[ref]))
            else:
                doc["omitted"].append(
                    {"ref": ref, "reason": "仅展示原答，不作现行规则补充"}
                )
        doc["fingerprint"] = supplements.digest(packet)
        supplements.validate(packet, doc)
        write(path, doc)


def apply_batch(data, snapshot, results):
    """Only new IDs. Previously reviewed answers, edits and missing records stay intact."""
    books, index = compile_data(data)
    validate(data, books, index)
    ledger = read(data / "coverage/2027.json")
    groups = {k: read(data / k / "2027.json") for k in ("pending", "doubts")}
    occupied = {
        c["qa"]["number"]: ("published", c["qa"]["id"]) for c in index["changes"]
    }
    for key in ("pending", "doubtful", "awaiting", "skipped", "unreviewed"):
        for n in ledger.get(key, []):
            occupied[n] = (key, None)
    for items in groups.values():
        for item in items:
            if item.get("reason") != "partial":
                n = item["number"]
                occupied[n] = (occupied[n][0], item["id"])
    rows = {row["id"]: row for row in snapshot["records"]}
    paths = set()

    def write(path, obj):
        relative = path.relative_to(data.parent).as_posix()
        if not ALLOWED.fullmatch(relative):
            raise ValueError("unexpected public path")
        supplements.write(path, obj)
        paths.add(relative)

    added = {}
    _, blocks = agent.load_books(data)
    for result in results:
        row = rows[result["id"]]
        head = agent.change_header(row)
        n, status = row["number"], result["status"]
        if (
            result["number"] != n
            or result["qa_sha256"] != head["qa_sha256"]
            or not re.fullmatch("[0-9]+", row["id"])
        ):
            raise ValueError("source mismatch")
        if n in occupied:
            # A push can succeed before the progress write or the network reply.
            previous, ident = occupied[n]
            if previous != status or ident not in (None, row["id"]):
                raise ValueError("public number already assigned")
            if (
                previous == "published"
                and read(data / "changes/2027" / (head["id"] + ".json"))
                != result["change"]
            ):
                raise ValueError("published answer changed")
            if previous in ("pending", "doubtful"):
                item = next(
                    r
                    for r in groups["pending" if previous == "pending" else "doubts"]
                    if r["number"] == n
                )
                if item.get("qa_sha256") != head["qa_sha256"] and any(
                    item.get(k) != v for k, v in head["qa"].items()
                ):
                    raise ValueError("existing source changed")
            continue
        path = data / "changes/2027" / (head["id"] + ".json")
        if path.exists() or any(row["id"] == ident for _, ident in occupied.values()):
            raise ValueError("existing source ID")
        if status == "published":
            change = result["change"]
            validate_change(change, head["id"], blocks, rows)
            write(path, change)
            added[head["id"]] = result
        elif status in {"pending", "doubtful", "awaiting", "skipped"}:
            ledger.setdefault(status, []).append(n)
            ledger[status].sort()
            item = dict(head["qa"], competition=head["event"], book=None)
            if status == "pending":
                item["qa_sha256"] = head["qa_sha256"]
                if result.get("withheld"):
                    for k in ("question", "answer", "book"):
                        del item[k]
                    item["withheld"] = True
                else:
                    item.update(
                        title=result["title"],
                        need=result["need"],
                        topic="条款核实",
                        excerpt=False,
                    )
                groups["pending"].append(item)
            if status == "doubtful":
                groups["doubts"].append(dict(item, reason=result["reason"]))
        else:
            raise ValueError("unknown decision")
        occupied[n] = (status, row["id"])
        ledger["total"] += 1
    if ledger["total"] == index["coverage"]["total"]:
        return []
    ledger["fetched_at"] = snapshot["fetched_at"]
    write(data / "coverage/2027.json", ledger)
    for key, items in groups.items():
        path = data / key / "2027.json"
        if items != read(path):
            write(path, items)
    books, index = compile_data(data)
    additions = events.pending(data, books, index, events.load_events(data, 2027))
    if {e["source"] for e in additions} != added.keys():
        raise ValueError("unexpected event set")
    for event in additions:
        if event["type"] != "qa.published" or event["revision"] != 1:
            raise ValueError("not an initial publication")
        write(data / "events/2027" / (event["id"] + ".json"), event)
    add_notes(data, books, index, added, write)
    validate(data, books, index)
    return sorted(paths)


def git(cwd, *args, ssh=None):
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    if ssh:
        env["GIT_SSH_COMMAND"] = ssh
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        timeout=150,
        check=True,
        text=True,
    ).stdout.strip()


@contextmanager
def checkout():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = root / "repo"
        git(
            root,
            "clone",
            "--single-branch",
            "--depth=1",
            "--no-tags",
            "-b",
            "main",
            "https://github.com/" + REPO,
            "repo",
        )
        if any(
            line.startswith(("120000 ", "160000 "))
            for line in git(repo, "ls-files", "-s").splitlines()
        ):
            raise ValueError("unexpected symlink or submodule in checkout")
        for rel in (
            "rm_hotfix/layout.py",
            "schemas/book.schema.json",
            "schemas/change.schema.json",
            "schemas/event.schema.json",
            "schemas/supplement.schema.json",
        ):
            if (repo / rel).read_bytes() != (ROOT / rel).read_bytes():
                raise ValueError("redeploy after schema or edition change")
        shutil.copytree(DATA / "books", repo / "data/books")
        data = repo / "data"
        original = BASE.copy()
        try:
            BASE.update(bbs_pins(data))
            for code in bbs_pins(data):
                book = compile_book(data / "bbs/2027" / f"{code}.json")
                supplements.write(data / "books" / f"{code}.json", book)
            yield repo
        finally:
            BASE.update(original)


def send(repo, paths, message, read_key, *, dry_run=False):
    root = repo.parent
    if paths:
        if not all(
            ALLOWED.fullmatch(path)
            or re.fullmatch(
                r"data/(?:bbs/2027/(?:editions|RMU[CL]A)|events/2027/2027-manual-RMU[CL]A-rev[1-9][0-9]*)\.json",
                path,
            )
            for path in paths
        ):
            raise ValueError("unexpected delivery path")
        git(repo, "add", "--", *paths)
        if git(repo, "diff", "--cached", "--name-only").splitlines() != paths:
            raise ValueError("unexpected staged files")
        git(repo, "diff", "--cached", "--check")
        git(
            repo,
            "-c",
            "user.name=RM-Hotfix Daily",
            "-c",
            "user.email=rmh-daily@users.noreply.github.com",
            "commit",
            "-m",
            message,
        )
    if paths or dry_run:
        key = root / "key"
        known = root / "hosts"
        known.write_text(HOST)
        key.touch(mode=0o600)
        key.write_bytes(read_key())
        ssh = shlex.join(
            [
                "ssh",
                "-F",
                "/dev/null",
                "-i",
                str(key),
                "-o",
                "BatchMode=yes",
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                f"UserKnownHostsFile={known}",
                "-o",
                "ConnectTimeout=30",
            ]
        )
        git(
            repo,
            "push",
            *(["--dry-run"] if dry_run else []),
            REMOTE,
            "HEAD:refs/heads/main",
            ssh=ssh,
        )
    return git(repo, "rev-parse", "HEAD")


def deliver(snapshot, results, read_key, *, dry_run=False, repo=None):
    if repo is None:
        with checkout() as workspace:
            return deliver(snapshot, results, read_key, dry_run=dry_run, repo=workspace)
    paths = apply_batch(repo / "data", snapshot, results)
    return send(
        repo,
        paths,
        f"Update Q&A after Codex review ({len(results)} records)",
        read_key,
        dry_run=dry_run,
    )
