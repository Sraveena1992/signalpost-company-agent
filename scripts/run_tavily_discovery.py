#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from norway_company_agent.discovery import (
    build_company_search_query,
    registry_email_domain_candidate,
    score_search_candidate,
)
from norway_company_agent.identity import apply_website_identity_gate
from norway_company_agent.website import fetch_website

ENDPOINT = "https://api.tavily.com/search"


def search(profile, api_key):
    query = build_company_search_query(profile)
    payload = json.dumps({
        "query": query,
        "search_depth": "basic",
        "max_results": 10,
        "include_answer": False,
        "include_raw_content": False,
    }).encode("utf-8")

    request = urllib.request.Request(
        ENDPOINT,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        data = json.load(response)

    return [
        {
            "url": result.get("url"),
            "title": result.get("title", ""),
            "snippet": result.get("content", ""),
            "rank": index,
            "provider": "tavily",
        }
        for index, result in enumerate(data.get("results", []), 1)
        if isinstance(result, dict) and result.get("url")
    ]


def discover(profile, api_key, *, include_registry_email=True):
    query = build_company_search_query(profile)
    results = search(profile, api_key)
    candidate_audit = []
    for result in results:
        assessed = score_search_candidate(profile, result)
        # Preserve the evidence needed to audit why a result was accepted,
        # rejected, or sent to a bounded crawl. Snippets are length-limited.
        parsed = urllib.parse.urlparse(assessed.get("url") or "")
        homepage_url = (
            urllib.parse.urlunparse((parsed.scheme, parsed.netloc, "/", "", "", ""))
            if parsed.scheme in {"http", "https"} and parsed.netloc
            else None
        )
        assessed.update({
            "homepage_url": homepage_url,
            "title": str(result.get("title") or "")[:500],
            "snippet": str(result.get("snippet") or "")[:1200],
            "rank": result.get("rank"),
            "provider": result.get("provider"),
            "query": result.get("query") or query,
        })
        candidate_audit.append(assessed)

    # An email domain copied from the official Brønnøysund record is a strong
    # discovery lead, but never ownership proof. Crawl it first and publish
    # only if the fetched homepage independently identifies the exact entity.
    email_lead = registry_email_domain_candidate(profile) if include_registry_email else None
    if email_lead:
        assessed = score_search_candidate(profile, email_lead)
        assessed.update({
            "candidate_type": "registry_email_domain",
            "homepage_url": email_lead["url"],
            "title": email_lead["title"],
            "snippet": email_lead["snippet"],
            "rank": 0,
            "provider": email_lead["provider"],
            "query": email_lead["query"],
            "crawl_candidate": True,
            "status": "accepted_for_crawl",
            "reasons": ["domain derived from official registry-listed email; homepage identity verification is still mandatory"],
        })
        candidate_audit.append(assessed)

    # Keep the complete scored result set for evaluator/auditor visibility.
    # Only non-directory, non-social HTTP(S) hosts with a minimum exact-name,
    # hostname, or organisation-number signal enter the bounded crawl queue.
    candidates = [
        item for item in candidate_audit
        if item.get("crawl_candidate") or item.get("publishable_candidate")
    ]
    candidates.sort(
        key=lambda item: (
            0 if item.get("candidate_type") == "registry_email_domain" else 1,
            -item.get("score", 0),
            item.get("rank") if item.get("rank") is not None else 10_000,
            item.get("url") or "",
        )
    )

    attempts = []
    crawl_metrics = {
        "requests": 0,
        "bytes": 0,
        "latencies_ms": [],
    }

    for candidate in candidates[:5]:
        try:
            crawl_url = candidate.get("homepage_url") or candidate["url"]
            website, operations = fetch_website(
                crawl_url,
                timeout=15,
            )
            crawl_metrics["requests"] += operations.get("requests", 0)
            crawl_metrics["bytes"] += operations.get("bytes", 0)
            crawl_metrics["latencies_ms"].extend(
                operations.get("latencies_ms", [])
            )
            gated = apply_website_identity_gate(
                profile,
                website,
            )
            assessment = gated.get("assessment") or {}
            verified = (
                website.get("status") == "available"
                and assessment.get("publishable") is True
            )

            attempts.append({
                "url": candidate["url"],
                "crawl_url": crawl_url,
                "verified": verified,
                "requests": operations.get("requests", 0),
                "identity_assessment": assessment,
            })

            if verified:
                return {
                    "status": "verified",
                    "query": query,
                    "website_url": website.get("source_url"),
                    "website_record": gated["website"],
                    "crawl_metrics": crawl_metrics,
                    "search_results": len(results),
                    "candidate_audit": candidate_audit,
                    "attempts": attempts,
                }

        except (ValueError, OSError, TimeoutError) as exc:
            attempts.append({
                "url": candidate["url"],
                "verified": False,
                "error": type(exc).__name__,
                "error_detail": str(exc)[:240],
            })

    return {
        "status": "not_verified",
        "query": query,
        "website_url": None,
        "attempts": attempts,
        "search_results": len(results),
        "candidate_audit": candidate_audit,
        "crawl_metrics": crawl_metrics,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--org", required=True)
    parser.add_argument("--municipality", default="")
    args = parser.parse_args()

    api_key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not api_key:
        parser.error("TAVILY_API_KEY is not configured")

    profile = {
        "name": args.name,
        "organisation_number": args.org,
        "municipality": args.municipality,
    }

    result = discover(profile, api_key)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
