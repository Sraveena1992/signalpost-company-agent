#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Direct CLI execution sets sys.path[0] to scripts/, not the repository root.
# Add both paths explicitly so `from scripts.*` imports work in Render and clean machines.
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from norway_company_agent.batch import attach_synthesis, profile_complete_for_modules, profiles_from_bulk, read_organisation_inputs, terminal_envelope, validate_envelopes  # noqa: E402
from norway_company_agent.evidence import evidence, utc_now  # noqa: E402
from norway_company_agent.discovery import registry_email_domain_candidate  # noqa: E402
from norway_company_agent.identity import apply_website_identity_gate  # noqa: E402
from norway_company_agent.official import accounting_obligation_assessment, fetch_official_modules  # noqa: E402
from norway_company_agent.website import fetch_website  # noqa: E402
from scripts.extract_company_site_activity import observation as site_activity_observation  # noqa: E402
from scripts.extract_company_site_news import observations as site_news_observations  # noqa: E402
from scripts.extract_company_site_jobs import observations as site_jobs_observations  # noqa: E402
from scripts.run_tavily_discovery import discover as tavily_discover  # noqa: E402
from scripts.run_nav_feed_500 import enrich as nav_enrich, fetch_json as nav_fetch_json  # noqa: E402


def discover_registry_email_website(profile: dict) -> tuple[dict | None, dict | None, dict]:
    """Try an official-registry email domain as a no-paid-search website lead."""
    metrics = {"requests": 0, "bytes": 0, "latencies_ms": []}
    candidate = registry_email_domain_candidate(profile)
    if not candidate:
        return None, None, metrics
    try:
        website, metrics = fetch_website(candidate["url"])
        gated = apply_website_identity_gate(profile, website)
        assessment = gated.get("assessment") or {}
        verified = website.get("status") == "available" and assessment.get("publishable") is True
        registry_record = (
            (profile.get("evidence") or {}).get("registry_live")
            or (profile.get("evidence") or {}).get("registry")
            or {}
        )
        registry_source_url = registry_record.get("source_url") or candidate["url"]
        discovery = evidence(
            "website_discovery",
            "available" if verified else "not_found",
            "official_registry_email_domain_then_independent_crawl",
            registry_source_url,
            value={
                "candidate_url": candidate["url"],
                "candidate_type": "registry_email_domain",
                "website_status": website.get("status"),
                "identity_assessment": assessment,
                "crawl_metrics": metrics,
            },
            note=(
                "Official registry email domain independently verified as the exact company's website."
                if verified
                else "Official registry email domain was tried as a discovery lead but did not pass exact-entity website verification."
            ),
        )
        return (gated["website"] if verified else None), discovery, metrics
    except Exception as exc:
        discovery = evidence(
            "website_discovery",
            "source_error",
            "official_registry_email_domain_then_independent_crawl",
            candidate["url"],
            value={"candidate_url": candidate["url"], "candidate_type": "registry_email_domain"},
            note=f"Registry email-domain crawl failed safely: {type(exc).__name__}",
        )
        return None, discovery, metrics


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Signalpost batch runner with Builderr terminal-state contract")
    parser.add_argument("--organisations", required=True, help="Evaluator company-number batch: JSON, JSONL, or text")
    parser.add_argument("--bulk", help="Optional frozen Brreg entity snapshot; without it, seed identity from the live official API")
    parser.add_argument("--output", required=True, help="Terminal envelope JSONL")
    parser.add_argument("--profiles-output", required=True, help="Evidence-rich profile JSONL")
    parser.add_argument("--report", required=True, help="Machine-readable run report")
    parser.add_argument("--previous-profiles", help="Optional prior profiles JSONL for an idempotent refresh diff")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expected-count", type=int, help="Optional exact input count; default is the batch's actual count")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--tavily-discovery", action="store_true", help="Enable optional Tavily website discovery")
    parser.add_argument("--tavily-max-requests", type=int, default=0, help="Optional global Tavily search cap; 0 means search each eligible company when --tavily-discovery is enabled")
    parser.add_argument("--checkpoint-every", type=int, default=25)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--nav-feed", action="store_true", help="Optional authorized NAV feed matching by exact employer org number")
    parser.add_argument("--nav-max-pages", type=int, default=250)
    parser.add_argument("--nav-max-details", type=int, default=10000)
    parser.add_argument(
        "--modules",
        default="registry,accounting_obligation,registry_live,financials,financial_history,roles,group,locations,website,public_activity",
        help="Comma-separated implemented modules",
    )
    args = parser.parse_args()

    if args.nav_feed and not os.environ.get("NAV_FEED_TOKEN", "").strip():
        parser.error("--nav-feed requires NAV_FEED_TOKEN from an authorized NAV consumer")
    if args.nav_max_pages < 1 or args.nav_max_details < 1:
        parser.error("NAV scan page and detail limits must be positive")
    if args.workers < 1 or args.checkpoint_every < 1:
        raise SystemExit("--workers and --checkpoint-every must be positive integers")

    started_at = utc_now()
    organisation_inputs = read_organisation_inputs(args.organisations)
    orgs = [item["organisation_number"] for item in organisation_inputs]
    if not orgs:
        raise SystemExit("The organisation batch is empty")
    expected_count = args.expected_count if args.expected_count is not None else len(orgs)
    if expected_count < 1 or len(orgs) != expected_count:
        raise SystemExit(f"Expected {expected_count} organisations, received {len(orgs)}")

    if args.bulk:
        profiles, registry_metadata = profiles_from_bulk(args.bulk, orgs)
    else:
        profiles = [{"organisation_number": org, "evidence": {}} for org in orgs]
        registry_metadata = {"mode": "live_official_registry", "requested": len(orgs), "selected": len(orgs)}

    annotations = {item["organisation_number"]: item for item in organisation_inputs}
    for profile in profiles:
        for key in ("evaluation_split", "sample_slice"):
            if key in annotations[profile["organisation_number"]]:
                profile[key] = annotations[profile["organisation_number"]][key]

    requested_modules = list(dict.fromkeys(item.strip() for item in args.modules.split(",") if item.strip()))
    # Identity is mandatory for attribution even when a caller customises other modules.
    if "registry_live" not in requested_modules:
        requested_modules.insert(0, "registry_live")
    fetch_modules = set(requested_modules) - {"registry", "accounting_obligation", "website"}
    operations = {"requests": 0, "bytes": 0, "latencies_ms": []}

    if args.tavily_discovery:
        if args.workers != 1:
            parser.error("--tavily-discovery requires --workers 1 for controlled API usage")
        if args.tavily_max_requests < 0:
            parser.error("--tavily-max-requests must be zero (unlimited) or a positive cap")
        if not os.environ.get("TAVILY_API_KEY", "").strip():
            parser.error("TAVILY_API_KEY is missing")

    tavily_usage = {"requests": 0, "verified": 0, "errors": 0}

    def enrich(profile: dict) -> tuple[dict, dict]:
        records, metrics = fetch_official_modules(profile["organisation_number"], fetch_modules)
        profile.setdefault("evidence", {}).update(records)

        live_registry = profile["evidence"].get("registry_live")
        if live_registry and live_registry.get("status") == "available" and isinstance(live_registry.get("value"), dict):
            # Normalised official identity fields are used for exact-company gating.
            for key, value in live_registry["value"].items():
                if value is not None:
                    profile[key] = value

        if "registry" in requested_modules and not profile["evidence"].get("registry"):
            if live_registry:
                profile["evidence"]["registry"] = {
                    **live_registry,
                    "field": "registry",
                }
            else:
                profile["evidence"]["registry"] = evidence(
                    "registry", "source_error", "official_registry_live",
                    "https://data.brreg.no/enhetsregisteret/api/enheter/" + profile["organisation_number"],
                    note="Registry lookup was not completed",
                )

        if "accounting_obligation" in requested_modules and not profile["evidence"].get("accounting_obligation"):
            if live_registry and live_registry.get("status") == "available":
                profile["evidence"]["accounting_obligation"] = accounting_obligation_assessment(profile)
            else:
                profile["evidence"]["accounting_obligation"] = evidence(
                    "accounting_obligation", "not_applicable", "official_rule_interpretation",
                    "https://www.brreg.no/",
                    note="Cannot assess without a verified registry identity",
                )

        website_metrics = {"requests": 0, "bytes": 0, "latencies_ms": []}
        if "website" in requested_modules:
            try:
                website_record, website_metrics = fetch_website(profile.get("website"))
                profile["evidence"]["website"] = apply_website_identity_gate(profile, website_record)["website"]
            except Exception as exc:
                profile["evidence"]["website"] = evidence(
                    "website", "source_error", "company_website",
                    str(profile.get("website") or "https://www.brreg.no/"),
                    note=f"Website module failed safely: {type(exc).__name__}",
                )

            # Use the official registry's company email domain before optional
            # paid search. This improves default website recall without a
            # third-party search API; exact homepage identity remains mandatory.
            email_website, email_discovery, email_metrics = discover_registry_email_website(profile)
            website_metrics["requests"] += email_metrics.get("requests", 0)
            website_metrics["bytes"] += email_metrics.get("bytes", 0)
            website_metrics["latencies_ms"].extend(email_metrics.get("latencies_ms", []))
            if email_discovery:
                profile["evidence"]["website_discovery"] = email_discovery
            if email_website:
                profile["evidence"]["website"] = email_website

        if (
            args.tavily_discovery
            and "website" in requested_modules
            and not (((((profile.get("evidence") or {}).get("website") or {}).get("value") or {}).get("identity_assessment") or {}).get("publishable"))
            and (args.tavily_max_requests == 0 or tavily_usage["requests"] < args.tavily_max_requests)
        ):
            tavily_usage["requests"] += 1
            try:
                discovery = tavily_discover(
                    profile,
                    os.environ["TAVILY_API_KEY"],
                    include_registry_email=False,
                )
                discovered_url = (
                    discovery.get("website_url")
                    if discovery.get("status") == "verified"
                    else None
                )
                crawl_metrics = discovery.get("crawl_metrics") or {}
                website_metrics["requests"] += crawl_metrics.get("requests", 0)
                website_metrics["bytes"] += crawl_metrics.get("bytes", 0)
                website_metrics["latencies_ms"].extend(
                    crawl_metrics.get("latencies_ms", [])
                )

                if discovered_url:
                    verified_record = discovery.get("website_record") or {}
                    if verified_record.get("status") == "available":
                        profile["evidence"]["website"] = verified_record
                        profile["evidence"]["website_discovery"] = evidence(
                            "website_discovery",
                            "available",
                            "tavily_search_then_independent_crawl",
                            discovered_url,
                            value={
                                "verified_page_url": discovered_url,
                                "query": discovery.get("query"),
                                "search_results": discovery.get("search_results"),
                                "candidate_audit": discovery.get("candidate_audit") or [],
                                "attempts": discovery.get("attempts") or [],
                                "crawl_metrics": discovery.get("crawl_metrics") or {},
                            },
                            note="Search candidate independently verified against registry identity; full bounded candidate audit retained.",
                        )
                        tavily_usage["verified"] += 1
                if discovery.get("status") != "verified":
                    profile["evidence"]["website_discovery"] = evidence(
                        "website_discovery", "not_found",
                        "tavily_search_then_independent_crawl",
                        "https://api.tavily.com/search",
                        value={
                            "query": discovery.get("query"),
                            "search_results": discovery.get("search_results"),
                            "candidate_count": len(discovery.get("candidate_audit") or []),
                            # Retain the prior summary key for downstream reports.
                            "candidate_attempts": len(discovery.get("attempts") or []),
                            "crawl_candidate_count": sum(
                                1 for item in (discovery.get("candidate_audit") or [])
                                if item.get("crawl_candidate") or item.get("publishable_candidate")
                            ),
                            "candidate_audit": discovery.get("candidate_audit") or [],
                            "attempts": discovery.get("attempts") or [],
                            "crawl_metrics": discovery.get("crawl_metrics") or {},
                        },
                        note="No candidate passed independent company website identity verification. All search candidates and rejection reasons are retained for review.",
                    )
            except Exception as exc:
                tavily_usage["errors"] += 1
                profile["evidence"]["website_discovery"] = evidence(
                    "website_discovery",
                    "source_error",
                    "tavily_search_then_independent_crawl",
                    "https://api.tavily.com/search",
                    note=f"Optional discovery failed safely: {type(exc).__name__}",
                )

        if "public_activity" in requested_modules:
            website_record = profile["evidence"].get("website") or {}
            website_value = website_record.get("value") or {}
            observations = []
            for extractor in (site_activity_observation,):
                try:
                    observation = extractor(profile)
                    if observation:
                        observations.append(observation)
                except Exception:
                    # A malformed optional activity extraction must not abort a company.
                    continue
            try:
                observations.extend(site_news_observations(profile))
            except Exception:
                # Malformed optional news extraction must not abort a company.
                pass
            try:
                observations.extend(site_jobs_observations(profile))
            except Exception:
                # Malformed optional jobs extraction must not abort a company.
                pass
            # A page reached by both site-activity and article discovery is one claim.
            unique_observations = {}
            for item in observations:
                identity = (item.get("signal_type"), item.get("source_url"))
                unique_observations.setdefault(identity, item)
            observations = list(unique_observations.values())
            website_source = website_value.get("final_url") or website_record.get("source_url") or "https://www.brreg.no/"
            website_time = website_record.get("retrieved_at") or utc_now()
            if observations:
                profile["evidence"]["public_activity"] = evidence(
                    "public_activity", "available", "verified_company_site_activity",
                    website_source, value={"observations": observations, "scope": "company-owned site activity only"},
                    retrieved_at=website_time,
                    content_sha256=website_value.get("content_sha256") or website_record.get("content_sha256"),
                )
            elif website_record.get("status") == "blocked":
                profile["evidence"]["public_activity"] = evidence(
                    "public_activity", "blocked", "verified_company_site_activity", website_source,
                    note="The company website blocked the bounded public-activity check.", retrieved_at=website_time,
                )
            elif website_record.get("status") == "source_error":
                profile["evidence"]["public_activity"] = evidence(
                    "public_activity", "source_error", "verified_company_site_activity", website_source,
                    note="The company website activity check failed.", retrieved_at=website_time,
                )
            elif website_record.get("status") == "not_found":
                profile["evidence"]["public_activity"] = evidence(
                    "public_activity", "not_applicable", "verified_company_site_activity", "https://www.brreg.no/",
                    note="No registered company website was available for this company-site-only activity check.",
                    retrieved_at=website_time,
                )
            elif not (website_value.get("identity_assessment") or {}).get("publishable"):
                profile["evidence"]["public_activity"] = evidence(
                    "public_activity", "ambiguous", "verified_company_site_activity", website_source,
                    note="Website identity did not pass the publication gate; activity was not attributed to this company.",
                    retrieved_at=website_time,
                )
            else:
                profile["evidence"]["public_activity"] = evidence(
                    "public_activity", "not_found", "verified_company_site_activity", website_source,
                    note="No publishable dated company-site activity was found in the bounded verified crawl.",
                    retrieved_at=website_time,
                    content_sha256=website_value.get("content_sha256") or website_record.get("content_sha256"),
                )

        metric = {
            "requests": len(metrics) + website_metrics["requests"],
            "bytes": sum(item.bytes_received for item in metrics) + website_metrics["bytes"],
            "latencies_ms": [item.elapsed_ms for item in metrics] + website_metrics["latencies_ms"],
        }
        profile["run_metrics"] = metric
        return profile, metric

    def safe_enrich(profile: dict) -> tuple[dict, dict]:
        try:
            return enrich(profile)
        except Exception as exc:
            # A single module/organisation exception must not drop this company
            # or abort the remaining batch. Preserve existing evidence and mark
            # every missing requested module with an explicit terminal failure.
            profile.setdefault("evidence", {})
            for module in requested_modules:
                if module not in profile["evidence"] or profile["evidence"][module].get("status") == "not_fetched":
                    profile["evidence"][module] = evidence(
                        module, "source_error", "batch_runner",
                        "https://data.brreg.no/enhetsregisteret/api/enheter/" + profile["organisation_number"],
                        note=f"Organisation enrichment failed safely: {type(exc).__name__}",
                    )
            profile["run_metrics"] = {"requests": 0, "bytes": 0, "latencies_ms": []}
            return profile, {"requests": 0, "bytes": 0, "latencies_ms": []}

    state: dict[str, dict] = {}
    resumed_profiles = 0
    profiles_output = Path(args.profiles_output)
    if args.resume and profiles_output.exists():
        prior = [json.loads(line) for line in profiles_output.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not set(item["organisation_number"] for item in prior).issubset(set(orgs)):
            raise SystemExit("Resume profile membership is not a subset of this batch")
        state = {
            item["organisation_number"]: item
            for item in prior
            if profile_complete_for_modules(item, requested_modules)
        }
        resumed_profiles = len(state)

    pending_profiles = [profile for profile in profiles if profile["organisation_number"] not in state]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(safe_enrich, profile): profile["organisation_number"] for profile in pending_profiles}
        for index, future in enumerate(as_completed(futures), 1):
            profile, metric = future.result()
            state[profile["organisation_number"]] = profile
            operations["requests"] += metric["requests"]
            operations["bytes"] += metric["bytes"]
            operations["latencies_ms"].extend(metric["latencies_ms"])
            if index % args.checkpoint_every == 0 or index == len(pending_profiles):
                checkpoint = [state[org] for org in orgs if org in state]
                write_jsonl(profiles_output, checkpoint)

    ordered_profiles = [state[org] for org in orgs]
    nav_report = {"enabled": False}
    if args.nav_feed:
        try:
            ordered_profiles, nav_report = nav_enrich(
                ordered_profiles,
                get=nav_fetch_json,
                token=os.environ["NAV_FEED_TOKEN"].strip(),
                max_pages=args.nav_max_pages,
                max_details=args.nav_max_details,
            )
            nav_report["enabled"] = True
        except (ValueError, OSError, RuntimeError) as exc:
            raise SystemExit("NAV enrichment failed safely: " + type(exc).__name__ + ": " + str(exc)) from None
    completed_at = utc_now()
    previous_by_org = {}
    if args.previous_profiles:
        previous_rows = [
            json.loads(line)
            for line in Path(args.previous_profiles).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        previous_ids = [str(row.get("organisation_number") or "") for row in previous_rows]
        if len(previous_ids) != len(set(previous_ids)):
            raise SystemExit("Previous profile snapshot contains duplicate organisation numbers")
        previous_by_org = {str(row["organisation_number"]): row for row in previous_rows}
    for profile in ordered_profiles:
        previous = previous_by_org.get(profile["organisation_number"])
        attach_synthesis(profile, previous)
    change_counts = {
        "companies_with_changes": sum(bool(profile.get("changes")) for profile in ordered_profiles),
        "companies_without_changes": sum(profile.get("synthesis", {}).get("change_status") == "no_material_changes" for profile in ordered_profiles),
        "companies_without_previous_snapshot": sum(profile.get("synthesis", {}).get("change_status") == "no_previous_snapshot" for profile in ordered_profiles),
        "changes": sum(len(profile.get("changes") or []) for profile in ordered_profiles),
    }
    envelopes = [
        terminal_envelope(profile, run_id=args.run_id, modules=requested_modules, started_at=started_at, completed_at=completed_at)
        for profile in ordered_profiles
    ]
    validation = validate_envelopes(envelopes, expected_count, orgs)
    write_jsonl(profiles_output, ordered_profiles)
    write_jsonl(Path(args.output), envelopes)
    latencies = sorted(operations.pop("latencies_ms"))
    operations["p50_ms"] = latencies[len(latencies) // 2] if latencies else None
    operations["p95_ms"] = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else None
    report = {
        "run_id": args.run_id,
        "started_at": started_at,
        "completed_at": completed_at,
        "expected_count": expected_count,
        "input_count": len(orgs),
        "emitted_envelopes": len(envelopes),
        "resumed_profiles": resumed_profiles,
        "profiles_fetched_this_run": len(pending_profiles),
        "modules": requested_modules,
        "registry": registry_metadata,
        "nav_job_feed": nav_report,
        "refresh": change_counts,
        "operations": operations,
        "third_party_cost_usd": None if args.tavily_discovery else 0.0,
        "cost_basis": (
            "Tavily usage may consume free credits or incur charges; monetary cost not calculated."
            if args.tavily_discovery
            else "Default modules make no paid model/API calls; excludes hosting and general infrastructure."
        ),
        "tavily_discovery": {
            "enabled": args.tavily_discovery,
            "max_requests": args.tavily_max_requests if args.tavily_discovery else 0,
            "search_attempts": tavily_usage["requests"],
            "verified_sites": tavily_usage["verified"],
            "errors": tavily_usage["errors"],
        },
        "validation": validation,
    }
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if validation["passed"] else 1)


if __name__ == "__main__":
    main()
