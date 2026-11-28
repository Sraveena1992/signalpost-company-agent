#!/usr/bin/env python3
"""Full 500-company evidence audit. Read-only: never edits source profiles.

Separates verified company-owned evidence, discovery leads, incomplete scans,
and unmeasured recall. It does not manufacture gold labels or an official score.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any

# Support both direct script execution (python scripts/file.py) and package
# execution/import (python -m scripts.file or tests importing scripts.file).
try:
    from extract_company_site_jobs import observations as site_job_observations
    from extract_company_site_news import observations as site_news_observations
except ModuleNotFoundError:
    from scripts.extract_company_site_jobs import observations as site_job_observations
    from scripts.extract_company_site_news import observations as site_news_observations


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def audit(profiles: list[dict[str, Any]], *, nav_profiles=None, google_news=None) -> tuple[list[dict], dict]:
    if len(profiles) != 500:
        raise ValueError(f"Expected exactly 500 profiles; got {len(profiles)}")
    orgs = [str(p.get("organisation_number") or "") for p in profiles]
    if any(len(x) != 9 or not x.isdigit() for x in orgs) or len(set(orgs)) != 500:
        raise ValueError("Expected 500 unique nine-digit organisation numbers")

    nav_by_org = {str(p["organisation_number"]): p for p in (nav_profiles or [])}
    google_by_org: dict[str, list[dict]] = {}
    for item in google_news or []:
        google_by_org.setdefault(str(item.get("organisation_number") or ""), []).append(item)

    rows = []
    module_states = Counter()
    source_gaps = []
    totals = Counter()
    for p in profiles:
        org = str(p["organisation_number"])
        ev = p.get("evidence") or {}
        website = ev.get("website") or {}
        wv = website.get("value") or {}
        identity = wv.get("identity_assessment") or {}
        discovered_social = wv.get("discovered_social_links") or wv.get("social_links") or []
        social_assessments = wv.get("social_link_assessments") or []
        owned_social = [x for x in social_assessments if x.get("ownership_verified") is True]
        site_news = site_news_observations(p, max_items=20)
        site_jobs = site_job_observations(p, max_items=20)
        activity = ev.get("public_activity") or {}
        activity_items = ((activity.get("value") or {}).get("observations") or [])
        nav_profile = nav_by_org.get(org) or p
        nav_evidence = (nav_profile.get("evidence") or {}).get("nav_jobs") or {}
        nav_value = nav_evidence.get("value") or {}
        nav_jobs = [x for x in nav_value.get("postings") or [] if x.get("active_verified") is True and x.get("employer_verified") is True]
        synthesis = p.get("synthesis") or {}
        brief = synthesis.get("decision_brief") or {}
        takeaways = brief.get("verified_takeaways") or []
        company = {
            "organisation_number": org,
            "company_name": p.get("name"),
            "website": {
                "status": website.get("status") or "missing",
                "identity_verified": identity.get("publishable") is True,
                "url": wv.get("final_url") or website.get("source_url"),
                "identity_reasons": identity.get("reasons") or [],
                "pages_crawled": len(wv.get("pages") or []),
                "candidate_audit_count": len(((ev.get("website_discovery") or {}).get("value") or {}).get("candidate_audit") or []),
            },
            "social": {
                "discovered_links": len(discovered_social),
                "assessed_links": len(social_assessments),
                "ownership_verified_links": len(owned_social),
                "published_links": len(wv.get("social_links") or []),
                "ownership_gap": max(0, len(discovered_social) - len(owned_social)),
            },
            "company_owned_news": {
                "verified_dated_articles": len(site_news),
                "urls": [x.get("source_url") for x in site_news],
            },
            "company_owned_jobs": {
                "verified_active_postings": len(site_jobs),
                "urls": [x.get("source_url") for x in site_jobs],
            },
            "nav_jobs": {
                "status": nav_evidence.get("status") or "not_run",
                "scan_complete": nav_value.get("scan_complete") is True,
                "verified_active_postings": len(nav_jobs),
            },
            "public_activity": {
                "status": activity.get("status") or "missing",
                "verified_observations": len(activity_items),
                "signal_types": sorted({str(x.get("signal_type") or "") for x in activity_items if isinstance(x, dict)}),
            },
            "social_posts": {
                "status": "not_collected",
                "verified_posts": 0,
                "note": "The current pipeline audits linked social accounts; it does not fetch and verify individual social posts. Do not count company-site articles as social posts.",
            },
            "synthesis": {
                "present": bool(synthesis),
                "decision_brief_present": bool(brief),
                "verified_takeaways": len(takeaways),
                "evidence_gaps": len(brief.get("evidence_gaps") or []),
                "next_verification_steps": len(brief.get("next_verification_steps") or []),
            },
            "independent_news_discovery_leads_review_required": len(google_by_org.get(org, [])),
        }
        rows.append(company)
        totals["website_verified"] += company["website"]["identity_verified"]
        totals["social_verified_companies"] += bool(owned_social)
        totals["social_verified_links"] += len(owned_social)
        totals["site_news_companies"] += bool(site_news)
        totals["site_news_articles"] += len(site_news)
        totals["site_job_companies"] += bool(site_jobs)
        totals["site_job_postings"] += len(site_jobs)
        totals["nav_job_companies"] += bool(nav_jobs)
        totals["nav_job_postings"] += len(nav_jobs)
        totals["public_activity_companies"] += bool(activity_items)
        totals["synthesis_companies"] += bool(synthesis)
        totals["decision_brief_companies"] += bool(brief)
        totals["verified_takeaways"] += len(takeaways)
        for module, record in ev.items():
            if isinstance(record, dict):
                module_states[f"{module}:{record.get('status') or 'unknown'}"] += 1
                if record.get("status") == "available" and (not record.get("source_url") or not record.get("retrieved_at")):
                    source_gaps.append({"organisation_number": org, "module": module})

    summary = {
        "scope": "Exactly 500 archived company profiles; offline audit of evidence already captured plus optional NAV/Google News enrichment files.",
        "companies": 500,
        "unique_organisation_numbers": len(set(orgs)),
        "coverage": {
            "verified_company_websites": totals["website_verified"],
            "companies_with_ownership_verified_social": totals["social_verified_companies"],
            "ownership_verified_social_links": totals["social_verified_links"],
            "companies_with_verified_company_owned_news": totals["site_news_companies"],
            "verified_company_owned_news_articles": totals["site_news_articles"],
            "companies_with_verified_company_site_jobs": totals["site_job_companies"],
            "verified_company_site_active_jobs": totals["site_job_postings"],
            "companies_with_verified_nav_jobs": totals["nav_job_companies"],
            "verified_nav_active_jobs": totals["nav_job_postings"],
            "companies_with_public_activity_observations": totals["public_activity_companies"],
            "companies_with_synthesis": totals["synthesis_companies"],
            "companies_with_decision_brief": totals["decision_brief_companies"],
            "verified_synthesis_takeaways": totals["verified_takeaways"],
            "independent_news_discovery_leads_review_required": sum(len(v) for v in google_by_org.values()),
        },
        "module_state_counts": dict(sorted(module_states.items())),
        "available_evidence_missing_source_or_timestamp": source_gaps,
        "recall": {
            "status": "NOT_MEASURED",
            "reason": "Requires independently collected expected facts for all 500 companies, including verified websites, social accounts/posts, news and active vacancies, then false-negative adjudication.",
        },
        "precision": {
            "status": "NOT_CERTIFIED",
            "reason": "Requires blind independent adjudication of a representative claim sample against original primary sources.",
        },
        "ux": {
            "status": "STATIC_ASSET_PRESENCE_ONLY",
            "note": "This report does not replace browser-based usability, accessibility, responsive-layout and task-completion testing.",
        },
        "scorecard": {
            "recall_50": "NOT_SCOREABLE_WITHOUT_GOLD_REFERENCE",
            "precision_evidence_30": "NOT_CERTIFIED_WITHOUT_INDEPENDENT_ADJUDICATION",
            "synthesis_12": "COVERAGE_COUNTS_REPORTED; quality requires rubric review",
            "ux_8": "REQUIRES_HUMAN_AND_BROWSER_REVIEW",
            "official_builderr_score": None,
        },
        "source_gaps_count": len(source_gaps),
        "claim_boundary": "A missing observation means not found in captured evidence, not proof that the company has no website, post, news or vacancy. Google News leads marked review_required are not verified claims.",
    }
    return rows, summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profiles", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--nav-profiles", type=Path)
    ap.add_argument("--google-news", type=Path)
    args = ap.parse_args()
    profiles = _read_jsonl(args.profiles)
    nav_profiles = _read_jsonl(args.nav_profiles) if args.nav_profiles else None
    google_news = _read_jsonl(args.google_news) if args.google_news else None
    rows, summary = audit(profiles, nav_profiles=nav_profiles, google_news=google_news)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "company-audit-500.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    (args.output_dir / "summary-500.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
