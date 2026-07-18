from app.services.resume_parser import parse_text

SAMPLE = """Jane Doe
San Francisco, CA
jane.doe@example.com | +1 (415) 555-0198
linkedin.com/in/janedoe | github.com/janedoe

SUMMARY
Backend engineer with 6 years building APIs.

SKILLS
Python, FastAPI, PostgreSQL, Docker, AWS, React, Machine Learning
"""


def test_parse_text_extracts_contacts():
    parsed = parse_text(SAMPLE)
    assert parsed["full_name"] == "Jane Doe"
    assert parsed["email"] == "jane.doe@example.com"
    assert parsed["phone"] is not None
    assert "linkedin" in parsed["links"]
    assert "github" in parsed["links"]


def test_parse_text_extracts_skills():
    parsed = parse_text(SAMPLE)
    skills = set(parsed["skills"])
    assert {"python", "fastapi", "postgresql", "docker", "aws", "react"} <= skills
    assert "machine learning" in skills


def test_parse_text_handles_empty():
    parsed = parse_text("")
    assert parsed["full_name"] is None
    assert parsed["email"] is None
    assert parsed["skills"] == []
