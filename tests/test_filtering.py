import pytest

from src.utils import is_valid_job, is_us_eligible, parse_location, parse_posted_at

test_cases = [
    # Should be ACCEPTED
    ("Senior Data Scientist – Agentic AI & Decision Intelligence", True),
    ("Staff Applied Scientist, ML – Recommendations", True),
    ("Software Engineer", True),
    ("Backend Engineer", True),
    ("Site Reliability Engineer", True),
    ("Machine Learning Engineer", True),
    ("AI Engineer", True),
    ("Data Platform Engineer", True),
    ("Senior MLE", True),  # Abbreviation
    ("SWE", True),  # Abbreviation
    ("Machine Leaning Engineer", True),  # Typo
    # Should be REJECTED
    ("Sales Engineer", False),  # 'Sales' is hard negative? Let's check config.
    ("Recruiter", False),
    ("HR Manager", False),
    ("Marketing Intern", False),
    ("Scientist, Biology", False),  # Missing ML/AI context
    ("Executive Assistant", False),
    ("Director of Engineering", False),  # 'Director' is hard negative
    ("VP of Product", False),  # 'VP' is hard negative
    ("Customer Support", False),
]


@pytest.mark.parametrize("title,expected", test_cases)
def test_title(title, expected):
    assert is_valid_job(title) == expected


def test_timezone_and_remote_locations():
    assert parse_posted_at("2026-10-01T12:30:00+05:30") == "2026-10-01T07:00:00Z"
    assert not is_us_eligible({"locations": [parse_location("London, UK"), parse_location("Remote")]})
    assert is_us_eligible({"locations": [parse_location("San Jose, CA"), parse_location("London")]})
    assert not parse_location("Remote - Toronto, CA")["is_us"]
    assert not parse_location("Jerusalem")["is_us"]
