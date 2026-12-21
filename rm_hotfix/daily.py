"""Private Cloud Run job. Publish new answers after Codex review, never edit old ones."""

import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator

from . import bbs_sync, delivery, fetch_bbs, fetch_qa, final_review, review
from .layout import ASSESSMENTS, BASE

STATE = "2027/progress.json"
FIELDS = (
    "question",
    "answer",
    "competition",
    "source",
    "question_files",
    "answer_files",
)


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode()


def fingerprints(records):
    return {
        r["id"]: hashlib.sha256(encode([r[k] for k in FIELDS])).hexdigest()
        for r in records
    }


def plan(records, prior):
    current = fingerprints(records)
    if len(current) != len(records) or len({r["number"] for r in records}) != len(
        records
    ):
        raise ValueError("duplicate record")
    selected = sorted(
        (r for r in records if prior.get(r["id"]) != current[r["id"]]),
        key=lambda r: r["number"],
    )
    added = sum(r["id"] not in prior for r in selected)
    return selected, {
        "new": added,
        "edited": len(selected) - added,
        "missing": sorted(prior.keys() - current.keys()),
    }


def validate_session(raw):
    data = json.loads(raw)
    if data.get("auth_mode") != "chatgpt" or not all(
        data.get("tokens", {}).get(k)
        for k in ("access_token", "refresh_token", "id_token")
    ):
        raise ValueError("managed ChatGPT login required")


def handoff(
    metrics, read_auth, write_auth, home, instructions, *, schema=None, images=()
):
    """Run Codex without repository access, tools or inherited credentials."""
    seed = read_auth()
    validate_session(seed)
    with tempfile.TemporaryDirectory(dir=home) as root:
        path = Path(root) / "auth.json"
        fetch_qa.atomic_write(path, seed)
        work = Path(root) / "work"
        work.mkdir()
        options = []
        if schema:
            (work / "schema.json").write_bytes(encode(schema))
            options.extend(["--output-schema", "schema.json"])
        for i, image in enumerate(images):
            name = f"image-{i}.webp"
            (work / name).write_bytes(image)
            options.extend(["--image", name])
        try:
            result = subprocess.run(
                [
                    "codex",
                    "exec",
                    "--model",
                    "gpt-6.3-astra",
                    "-c",
                    'model_reasoning_effort="high"',
                    "--ephemeral",
                    "--color",
                    "never",
                    "--skip-git-repo-check",
                    "--sandbox",
                    "read-only",
                    "--no-subagents",
                    "--disable",
                    "shell_tool",
                    "--disable",
                    "plugins",
                    "-c",
                    'cli_auth_credentials_store="file"',
                    "-c",
                    'web_search="disabled"',
                    *options,
                    "-o",
                    "summary.txt",
                    "-",
                ],
                check=False,
                input=instructions.encode() + b"\n" + encode(metrics),
                cwd=work,
                env={"PATH": os.environ["PATH"], "CODEX_HOME": root, "HOME": root},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=240,
            )
            # Only the CLI header is eligible for logging, never its transcript.
            header = (result.stderr or b"")[:1500].split(b"\nuser\n", 1)[0]
            for pattern in (
                rb"^model:\s*(gpt-[a-zA-Z0-9.-]{1,48}) *$",
                rb"^reasoning effort:\s*(none|minimal|low|medium|high|xhigh) *$",
            ):
                match = re.search(pattern, header, re.MULTILINE)
                if match:
                    print("Codex", match.group(0).decode())
            if result.returncode:
                raise RuntimeError("codex exec failed")
            report = (work / "summary.txt").read_bytes()
            if not report.strip():
                raise ValueError("empty summary")
            return report
        finally:
            updated = path.read_bytes()
            if updated != seed:
                validate_session(updated)
                write_auth(updated)
                print("Codex session rotated")


@contextmanager
def single_run(bucket):
    # One task per execution does not serialize separate executions.
    from google.api_core.exceptions import PreconditionFailed

    lock = bucket.blob("2027/running")
    try:
        lock.upload_from_string(
            os.environ["CLOUD_RUN_EXECUTION"], if_generation_match=0
        )
    except PreconditionFailed:
        lock.reload()
        # Cloud Run kills the task after 2h. Never steal a live lease.
        if datetime.now(UTC) - lock.time_created < timedelta(hours=3):
            raise RuntimeError("another execution is active") from None
        lock.upload_from_string(
            os.environ["CLOUD_RUN_EXECUTION"], if_generation_match=lock.generation
        )
    try:
        yield
    finally:
        lock.delete(if_generation_match=lock.generation)


def verify_editions(progress):
    # PDF upgrades still require a coordinated deployment. BBS editions come from main.
    if set(progress["books"]) != set(BASE) or any(
        progress["books"][code] != digest
        for code, digest in BASE.items()
        if code not in ASSESSMENTS
    ):
        raise ValueError("PDF edition changed")


def draft(snapshot, selected, directory, bucket, *, data=review.DATA):
    books, blocks = review.load_books(data)
    library = review.agent.RankedLibrary(books, snapshot["records"], hybrid=True)
    packets = []
    digests = fingerprints(selected)
    for row in selected:
        key = hashlib.sha256(
            encode(
                [
                    BASE,
                    row["id"],
                    row["number"],
                    digests[row["id"]],
                    review.vision.sources(row, directory / "answer_images"),
                ]
            )
        ).hexdigest()
        cached = bucket.blob("2027/drafts/" + key + ".json")
        if cached.exists():
            packet = json.loads(cached.download_as_bytes())
        else:
            packet = review.review_one(
                row,
                library,
                books,
                blocks,
                directory,
                image_dir=directory / "answer_images",
            )
            cached.upload_from_string(encode(packet), content_type="application/json")
        packets.append(packet)
        print("draft ready", row["number"])
    return review.write_queue(directory, packets)


def finalize(
    bucket, get_secret, save_session, snapshot, rows, directory, *, data=review.DATA
):
    def invoke(data, images):
        return handoff(
            data,
            lambda: get_secret("rmh-codex"),
            save_session,
            Path.home(),
            final_review.PROMPT,
            schema=final_review.SCHEMA,
            images=images,
        )

    return final_review.review_new(snapshot, rows, directory, bucket, invoke, data=data)


def run(bucket, get_secret, save_session, today, *, repo=None, bbs=None):
    data = repo / "data" if repo else review.DATA
    state = bucket.get_blob(STATE)
    if state is None:
        raise RuntimeError("initialize a reviewed baseline before running")
    progress = json.loads(state.download_as_bytes(if_generation_match=state.generation))
    verify_editions(progress)
    prefix = f"2027/runs/{today}/"
    summary = bucket.blob(prefix + "summary.txt")
    if progress.get("day") != today:
        urls = {}
        snapshot = fetch_qa.fetch(image_urls=urls)
        rows = snapshot["records"]
        selected, info = plan(rows, progress["seen"])
        fresh = [r for r in selected if r["id"] not in progress["seen"]]
        info.update(
            day=today,
            total=len(rows),
            focus=[],
            quick=[],
            drafts=0,
            edits=[r["number"] for r in selected if r["id"] in progress["seen"]],
            published=[],
            pending=[],
            doubtful=[],
            awaiting=[],
            skipped=[],
        )
        if bbs is not None:
            info["bbs"] = {k: bbs[k]["status"] for k in ASSESSMENTS}
        if selected:
            # A private snapshot makes the handoff reproducible even after later edits.
            bucket.blob(prefix + "snapshot.json").upload_from_string(encode(snapshot))
            with tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                fetch_qa.cache_images(selected, urls, directory)
                os.environ["DEEPSEEK_API_KEY"] = (
                    get_secret("rmh-deepseek").decode().strip()
                )
                try:
                    queue = draft(snapshot, selected, directory, bucket, data=data)
                finally:
                    os.environ.pop("DEEPSEEK_API_KEY", None)
                for item in queue["items"]:
                    info[item["priority"]].append(item["number"])
                    if review.read(directory / item["file"])["change"]:
                        info["drafts"] += 1
                for file in [
                    *directory.glob("cases/*.json"),
                    *directory.glob("answer_images/*"),
                    directory / "queue.json",
                    directory / "review.md",
                ]:
                    bucket.blob(
                        prefix + file.relative_to(directory).as_posix()
                    ).upload_from_filename(str(file))
                if fresh:
                    results = finalize(
                        bucket,
                        get_secret,
                        save_session,
                        snapshot,
                        fresh,
                        directory,
                        data=data,
                    )
                    if [r["id"] for r in results] != [r["id"] for r in fresh]:
                        raise ValueError("incomplete final review")
                    bucket.blob(prefix + "final.json").upload_from_string(
                        encode(results)
                    )
                    for result in results:
                        info[result["status"]].append(result["number"])
                    # Only an acknowledged push (or a verified replay) advances the cursor.
                    info["commit"] = delivery.deliver(
                        snapshot, results, lambda: get_secret("rmh-github"), repo=repo
                    )
        bucket.blob(prefix + "run.json").upload_from_string(encode(info))
        # Keep missing IDs. A disappearance never authorizes withdrawal.
        progress["seen"].update(fingerprints(rows))
        progress["books"] = BASE.copy()
        progress["day"] = today
        state.upload_from_string(encode(progress), if_generation_match=state.generation)
    if summary.exists():
        print("daily handoff already complete", today)
        return
    info = json.loads(bucket.blob(prefix + "run.json").download_as_bytes())
    metrics = {
        **{k: v for k, v in info.items() if k != "commit"},
        "missing": len(info["missing"]),
        "awaiting_review": len(info.get("pending", [])) + info["edited"],
    }
    print("handoff ready", today, info["new"], info["edited"], info["drafts"])
    report = handoff(
        metrics,
        lambda: get_secret("rmh-codex"),
        save_session,
        Path.home(),
        Path("instructions.md").read_text(),
    )
    summary.upload_from_string(report, content_type="text/plain; charset=utf-8")
    print("daily summary saved", today)


def check_publish(bucket, get_secret, save_session, repo):
    """Rehearse on an existing public Q&A. No new Git refs or daily state writes."""
    snapshot = fetch_qa.fetch()
    row = next(r for r in snapshot["records"] if r["number"] == 760)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        os.environ["DEEPSEEK_API_KEY"] = get_secret("rmh-deepseek").decode().strip()
        try:
            draft(snapshot, [row], directory, bucket, data=repo / "data")
        finally:
            os.environ.pop("DEEPSEEK_API_KEY", None)
        (result,) = finalize(
            bucket,
            get_secret,
            save_session,
            snapshot,
            [row],
            directory,
            data=repo / "data",
        )
        if result["status"] == "published":
            for unit in result["change"]["units"]:
                target = unit["primary_target"]
                print("sample target", target["book"], target["block"])
    head = delivery.deliver(
        snapshot, [], lambda: get_secret("rmh-github"), dry_run=True, repo=repo
    )
    print("GitHub dry run verified", head)


def sync_articles(repo, bucket, get_secret, save_session, today, *, preview=False):
    state = bucket.get_blob(STATE)
    progress = json.loads(state.download_as_bytes(if_generation_match=state.generation))
    verify_editions(progress)
    prefix = f"2027/runs/{today}/bbs"
    if preview:
        prefix = f"2027/previews/{today}/bbs"

    def audit(material):
        key = hashlib.sha256(
            encode([bbs_sync.PROMPT, bbs_sync.SCHEMA, material])
        ).hexdigest()
        cache = bucket.blob("2027/bbs-reviews/" + key + ".json")
        if cache.exists():
            return json.loads(cache.download_as_bytes())
        raw = handoff(
            material,
            lambda: get_secret("rmh-codex"),
            save_session,
            Path.home(),
            bbs_sync.PROMPT,
            schema=bbs_sync.SCHEMA,
        )
        result = json.loads(raw)
        Draft202012Validator(bbs_sync.SCHEMA).validate(result)
        cache.upload_from_string(raw, content_type="application/json")
        return result

    try:
        sources = fetch_bbs.collect(2027)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        report = {
            code: {"status": "fetch_failed", "error": type(exc).__name__}
            for code in ASSESSMENTS
        }
    else:
        bucket.blob(prefix + "-snapshot.json").upload_from_string(encode(sources))
        report = bbs_sync.sync(
            repo, sources, audit, lambda: get_secret("rmh-github"), dry_run=preview
        )
    for code in ASSESSMENTS:
        print("BBS", code, report[code]["status"], len(report[code].get("changes", [])))
    bucket.blob(prefix + ".json").upload_from_string(
        encode(report), content_type="application/json"
    )
    if not preview and progress["books"] != BASE:
        progress["books"] = BASE.copy()
        state.upload_from_string(encode(progress), if_generation_match=state.generation)
    return report


def main():
    from google.cloud import secretmanager, storage

    def stop(*_):
        raise TimeoutError("shutdown")

    signal.signal(signal.SIGTERM, stop)
    os.umask(0o077)
    project = os.environ["PROJECT_ID"]
    bucket = storage.Client(project=project).bucket(os.environ["BUCKET"])
    secrets = secretmanager.SecretManagerServiceClient()

    def get_secret(name):
        path = f"projects/{project}/secrets/{name}/versions/latest"
        return secrets.access_secret_version(name=path).payload.data

    def save_session(raw):
        secrets.add_secret_version(
            parent=f"projects/{project}/secrets/rmh-codex",
            payload={"data": raw},
            retry=None,
            timeout=8,
        )

    with single_run(bucket):
        if sys.argv[1:] == ["--check-model"]:
            handoff(
                {},
                lambda: get_secret("rmh-codex"),
                save_session,
                Path.home(),
                "Respond with OK. Do not use any tools.",
            )
            print("Codex session verified")
            return
        args = sys.argv[1:]
        if args not in ([], ["--check-publish"], ["--check-bbs"], ["--sync-bbs"]):
            raise ValueError("unexpected arguments")
        today = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        with delivery.checkout() as repo:
            if args == ["--check-publish"]:
                check_publish(bucket, get_secret, save_session, repo)
                return
            report = sync_articles(
                repo,
                bucket,
                get_secret,
                save_session,
                today,
                preview=args == ["--check-bbs"],
            )
            if not args:
                run(bucket, get_secret, save_session, today, repo=repo, bbs=report)
            if any(report[c]["status"] == "fetch_failed" for c in ASSESSMENTS):
                raise RuntimeError("BBS collection failed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - redact all cloud failures
        # Do not forward server responses, subprocess output or credentials to logs.
        trace = exc.__traceback__
        while trace.tb_next and "/app/" in trace.tb_next.tb_frame.f_code.co_filename:
            trace = trace.tb_next
        print(
            "daily failed",
            type(exc).__name__,
            trace.tb_frame.f_code.co_name,
            trace.tb_lineno,
            file=sys.stderr,
        )
        sys.exit(1)
