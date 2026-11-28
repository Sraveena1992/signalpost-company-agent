from norway_company_agent.discovery import score_search_candidate


def test_exact_company_and_org_result_can_crawl_brand_domain_without_legal_name_host():
    profile = {
        "name": "Norsk Fiskeeksport AS",
        "organisation_number": "923609016",
        "municipality": "NOTODDEN",
    }
    result = {
        "url": "https://nfe.example/",
        "title": "Norsk Fiskeeksport AS — official company website",
        "snippet": "Norwegian seafood company. Organisation number 923609016.",
        "rank": 1,
        "provider": "fixture",
    }

    decision = score_search_candidate(profile, result)

    assert decision["publishable_candidate"] is True
    assert decision["status"] == "accepted_for_crawl"
    # This only authorizes a bounded crawl; publication is still identity-gated.
    assert decision["method"] == "deterministic_search_candidate_identity_v1"


def test_company_directory_remains_blocked_even_with_exact_company_details():
    profile = {
        "name": "Norsk Fiskeeksport AS",
        "organisation_number": "923609016",
        "municipality": "NOTODDEN",
    }
    result = {
        "url": "https://proff.no/company/norsk-fiskeeksport",
        "title": "Norsk Fiskeeksport AS 923609016",
        "snippet": "Norsk Fiskeeksport AS, organisation number 923609016.",
    }

    decision = score_search_candidate(profile, result)

    assert decision["publishable_candidate"] is False
    assert decision["status"] == "rejected"
