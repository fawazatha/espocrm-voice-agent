from backend.agent.tools.email_spelling import email_spelling_question

import pytest

# First name, last name, email, and the part of the address to ask about
CASES = [
    # From a recorded call, before and after the name was corrected
    ("Marina", "Falkov", "marina.folkoff@example.com", "folkoff"),
    ("Marina", "Wolkow", "marina.folkoff@example.com", "folkoff"),
    ("Sarah", "Chan", "sarah.chen@example.com", "chen"),
    ("Jon", "Webb", "john@example.com", "john"),
    # The address matches the name, shortens it, or has nothing to do with it
    ("Marina", "Wolkow", "marina.wolkow@example.com", ""),
    ("Marina", "Wolkow", "mwolkow@example.com", ""),
    ("Marina", "Wolkow", "marinawolkow92@example.com", ""),
    ("José", "Muñoz", "jose.munoz@example.com", ""),
    ("Mary-Jane", "O'Brien", "maryjane.obrien@example.com", ""),
    ("Jeffrey", "Clay", "jeff@example.com", ""),
    ("Priya", "Shah", "support@example.com", ""),
    ("Priya", "", "priya@example.com", ""),
    ("Priya", "Shah", "", ""),
]


@pytest.mark.parametrize(("first_name", "last_name", "email", "asked_about"), CASES)
def test_only_a_misheard_spelling_is_asked_about(first_name: str, last_name: str, email: str, asked_about: str):
    question = email_spelling_question({"first_name": first_name, "last_name": last_name, "email": email})
    assert (f'"{asked_about}"' in question) if asked_about else question == ""
