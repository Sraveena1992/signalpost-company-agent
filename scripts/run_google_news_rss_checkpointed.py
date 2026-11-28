#!/usr/bin/env python3
"""Checkpointed Google News RSS title-discovery experiment.

Discovery only: output is not verified company-owned news evidence.
Writes a checkpoint and refreshed output/report after each completed company.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

LEGAL = {"as", "asa", "sa", "ba", "da", "ans", "enk", "nuf", "sti"}
UA = "SignalpostResearchPOC/1.1 (https://builderr.ai; bounded qualification run)"


def exact_title_match(company_name: str, title: str) -> bool:
    company_tokens = re.findall(r"[a-z0-9æøå]+", str(company_name or "").casefold())
    title_tokens = re.findall(r"[a-z0-9æøå]+", str(title or "").rsplit(" - ", 1)[0].casefold())
    if not company_tokens or not title_tokens or len(company_tokens) > len(title_tokens):
        return False
    allowed_predecessors = {"av", "for", "fra", "hos", "i", "med", "om", "på", "til", "og", "kjøper", "velger"}
    for index in range(len(title_tokens) - len(company_tokens) + 1):
        if title_tokens[index:index + len(company_tokens)] == company_tokens:
            if index == 0 or title_tokens[index - 1] in allowed_predecessors:
                return True
    return False


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def fetch(profile: dict, limit: int, years: int, timeout: float) -> tuple[list[dict], dict]:
    org = str(profile["organisation_number"])
    query = urllib.parse.quote(f'"{profile["name"]}" when:{years}y')
    url = f"https://news.google.com/rss/search?q={query}&hl=no&gl=NO&ceid=NO:no"
    started = time.monotonic()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(2_000_000)
        root = ET.fromstring(raw)
        retrieved_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        output, seen = [], set()
        for item in root.findall(".//item"):
            title = str(item.findtext("title") or "").strip()
            link = str(item.findtext("link") or "").strip()
            publisher = str(item.findtext("source") or "").strip()
            if not link or not exact_title_match(profile["name"], title):
                continue
            key = (title.casefold(), publisher.casefold())
            if key in seen:
                continue
            seen.add(key)
            try:
                published_at = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            except Exception:
                published_at = None
            digest = hashlib.sha256(raw + title.encode("utf-8") + publisher.encode("utf-8")).hexdigest()
            output.append({
                "id": "google-news-title-" + hashlib.sha256(f"{org}|{title}|{publisher}".encode()).hexdigest()[:24],
                "organisation_number": org,
                "platform": "news",
                "signal_type": "public_mention",
                "source_url": link,
                "retrieved_at": retrieved_at,
                "published_at": published_at,
                "content_sha256": digest,
                "exact_entity": True,
                "identity_proof": [
                    {"type": "exact_legal_name_in_news_title", "value": profile["name"]},
                    {"type": "publisher_label", "value": publisher},
                ],
                "acquisition_mode": "rights_review_experiment",
                "rights_status": "review_required",
                "source_class": "public_news",
                "evidence_span": title,
                "text": title,
                "publisher": publisher,
                "strategy": "independent_news_discovery",
            })
            if len(output) >= limit:
                break
        return output, {"organisation_number": org, "items": len(root.findall(".//item")), "accepted": len(output), "elapsed_seconds": round(time.monotonic() - started, 2)}
    except Exception as exc:
        return [], {"organisation_number": org, "items": 0, "accepted": 0, "elapsed_seconds": round(time.monotonic() - started, 2), "error": f"{type(exc).__name__}: {str(exc)[:180]}"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Checkpointed Google News RSS exact-title discovery experiment (not verification).")
    parser.add_argument("--profiles", required=True)
    parser.add_argument("--organisations", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--per-company", type=int, default=10)
    parser.add_argument("--years", type=int, default=2)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=12.0)
    args = parser.parse_args()
    if args.per_company < 1 or args.years < 1 or args.timeout <= 0:
        parser.error("--per-company and --years must be >= 1; --timeout must be > 0")

    profiles_path, orgs_path = Path(args.profiles), Path(args.organisations)
    output_path, report_path = Path(args.output), Path(args.report)
    checkpoint_path = Path(args.checkpoint) if args.checkpoint else Path(str(output_path) + ".checkpoint.json")
    wanted = [line.strip() for line in orgs_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    profiles = {str(row["organisation_number"]): row for row in (json.loads(line) for line in profiles_path.read_text(encoding="utf-8").splitlines() if line.strip())}
    missing = [org for org in wanted if org not in profiles]
    if missing:
        parser.error(f"{len(missing)} organisation numbers are missing from profiles; first: {missing[0]}")
    if len(set(wanted)) != len(wanted):
        parser.error("organisations file contains duplicate organisation numbers")

    fingerprint_payload = {
        "organisations": wanted,
        "profile_names": {org: profiles[org].get("name") for org in wanted},
        "per_company": args.per_company,
        "years": args.years,
        "timeout": args.timeout,
    }
    fingerprint = hashlib.sha256(json.dumps(fingerprint_payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    completed: dict[str, dict] = {}
    if checkpoint_path.exists():
        saved = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if saved.get("fingerprint") != fingerprint:
            parser.error(f"checkpoint fingerprint mismatch; use a new --checkpoint path: {checkpoint_path}")
        completed = saved.get("completed", {})
        print(f"RESUME: {len(completed)}/{len(wanted)} companies already checkpointed", flush=True)

    def snapshot() -> tuple[list[dict], list[dict]]:
        observations, results = [], []
        for org in wanted:
            item = completed.get(org)
            if not item:
                continue
            observations.extend(item.get("observations", []))
            results.append(item["status"])
        order = {org: index for index, org in enumerate(wanted)}
        observations.sort(key=lambda row: (order[row["organisation_number"]], row.get("published_at") or "", row["id"]))
        results.sort(key=lambda row: order[row["organisation_number"]])
        return observations, results

    def persist() -> None:
        observations, results = snapshot()
        atomic_write(output_path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in observations))
        report = {
            "connector": "google_news_rss_checkpointed_exact_title_experiment_v1",
            "status": "complete" if len(completed) == len(wanted) else "in_progress",
            "companies": len(wanted),
            "companies_completed": len(completed),
            "companies_with_mentions": len({row["organisation_number"] for row in observations}),
            "observations": len(observations),
            "lookback_years": args.years,
            "errors": sum("error" in row for row in results),
            "claim_boundary": "Discovery-only experimental titles from Google News RSS. Publisher article bodies, company ownership and storage rights are not independently verified; these cannot be treated as verified company-owned news or earn strict evidence points.",
            "company_results": results,
        }
        atomic_write(report_path, json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        checkpoint = {"fingerprint": fingerprint, "completed": completed}
        atomic_write(checkpoint_path, json.dumps(checkpoint, ensure_ascii=False) + "\n")

    pending = [org for org in wanted if org not in completed]
    print(f"START: {len(pending)} pending / {len(wanted)} total; workers={max(1, min(args.workers, 4))}; timeout={args.timeout}s", flush=True)
    if not pending:
        persist()
    else:
        with ThreadPoolExecutor(max_workers=max(1, min(args.workers, 4))) as pool:
            futures = {pool.submit(fetch, profiles[org], args.per_company, args.years, args.timeout): org for org in pending}
            try:
                for future in as_completed(futures):
                    org = futures[future]
                    rows, status = future.result()
                    completed[org] = {"status": status, "observations": rows}
                    persist()
                    done = len(completed)
                    print(f"PROGRESS: {done}/{len(wanted)} org={org} leads={len(rows)}" + (f" error={status['error']}" if "error" in status else ""), flush=True)
            except KeyboardInterrupt:
                print("INTERRUPTED: saving completed companies before exit...", flush=True)
                for future in futures:
                    future.cancel()
                persist()
                raise
        persist()
    observations, results = snapshot()
    print(json.dumps({
        "status": "complete" if len(completed) == len(wanted) else "in_progress",
        "companies_completed": len(completed),
        "companies_total": len(wanted),
        "observations": len(observations),
        "errors": sum("error" in row for row in results),
        "output": str(output_path),
        "report": str(report_path),
        "checkpoint": str(checkpoint_path),
    }, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
