from scripts.run_full_500_evidence_audit import audit


def test_full_500_audit_requires_exactly_500_unique_companies():
    try:
        audit([{"organisation_number": str(100000000 + i)} for i in range(499)])
    except ValueError as exc:
        assert "exactly 500" in str(exc)
    else:
        raise AssertionError("500-company audit must reject incomplete inputs")


def test_full_500_audit_separates_verified_facts_from_discovery_leads():
    profiles = []
    for i in range(500):
        org = str(900000000 + i)
        profiles.append({
            "organisation_number": org,
            "name": f"Example Company {i} AS",
            "evidence": {
                "website": {
                    "status": "available",
                    "source_url": f"https://example{i}.no/",
                    "retrieved_at": "2026-11-28T00:00:00Z",
                    "value": {
                        "final_url": f"https://example{i}.no/",
                        "identity_assessment": {"publishable": True, "score": 0.95},
                        "pages": [],
                        "discovered_social_links": [{"platform": "linkedin", "url": f"https://linkedin.com/company/example{i}"}],
                        "social_link_assessments": [{"ownership_verified": False}],
                        "social_links": [],
                    },
                },
                "website_discovery": {"status": "not_found", "value": {"candidate_audit": [{"url": "https://candidate.no"}]}},
                "public_activity": {"status": "not_found", "value": {"observations": []}},
            },
            "synthesis": {"decision_brief": {"verified_takeaways": [], "evidence_gaps": ["news"], "next_verification_steps": ["verify news"]}},
        })
    leads = [{"organisation_number": "900000000", "rights_status": "review_required"}]
    rows, summary = audit(profiles, google_news=leads)
    assert len(rows) == 500
    assert summary["coverage"]["verified_company_websites"] == 500
    assert summary["coverage"]["companies_with_ownership_verified_social"] == 0
    assert summary["coverage"]["independent_news_discovery_leads_review_required"] == 1
    assert summary["recall"]["status"] == "NOT_MEASURED"
    assert summary["scorecard"]["official_builderr_score"] is None


def test_full_500_audit_cli_imports_when_executed_as_script():
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "run_full_500_evidence_audit.py"
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--profiles" in result.stdout
    assert "--output-dir" in result.stdout
