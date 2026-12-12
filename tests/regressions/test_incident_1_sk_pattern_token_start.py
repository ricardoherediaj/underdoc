"""Incident 1 (docs/incidents.md): the certification secrets check flagged "task-decomposition" as an sk- key.

Bad code: `scripts/check_certification.py` at aefee9e, pattern `sk-[A-Za-z0-9_-]{16,}` with no token start.
Fixed in #12 (b3d4b93).
"""

import check_certification

# The URL from Brown's eval data that made the no-secrets item fail on main.
BROWN_EVAL_URL = "https://www.amazon.science/blog/how-task-decomposition-and-smaller-llms-can-make-ai-more-affordable"


def test_incident_1_sk_inside_a_word_is_not_a_secret():
    assert not any(pattern.search(BROWN_EVAL_URL) for pattern in check_certification.SECRET_PATTERNS)


def test_incident_1_a_real_sk_key_is_still_a_secret():
    key = "sk-" + "a1B2c3D4e5F6g7H8i9J0"

    assert any(pattern.search(f"OPENAI_API_KEY={key}") for pattern in check_certification.SECRET_PATTERNS)
