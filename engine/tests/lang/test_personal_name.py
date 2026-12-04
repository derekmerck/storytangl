from enum import Enum

import pytest

from tangl.lang.personal_name import PersonalName, Gender

@pytest.fixture
def full_name():
    return PersonalName(
        given_name="Jonathan",
        middle_name="Quincy",
        family_name="Smith",
        title="Mr.",
        suffix="Jr.",
        nickname="Jack",
        gender=Gender.XY
    )

def test_from_full_name():
    name = PersonalName.from_full_name("Dr. Jane Marie Doe")
    assert name.given_name == "Jane"
    assert name.middle_name == "Marie"
    assert name.family_name == "Doe"
    assert name.title == "Dr."

def test_is_xx():
    name_xx = PersonalName(gender=Gender.XX)
    name_xy = PersonalName(gender=Gender.XY)
    assert name_xx.is_xx() is True
    assert name_xx.is_xx(Gender.XY) is False
    assert name_xy.is_xx() is False
    assert name_xx.is_xx(Gender.XX) is True

def test_get_title(full_name):
    assert full_name.get_title() == "Mr."
    assert full_name.get_title(Gender.XX) == "Ms."

def test_name(full_name):
    assert full_name.name() == "Jonathan"

def test_familiar_name(full_name):
    assert full_name.familiar_name() == "Jack"

def test_formal_name(full_name):
    assert full_name.formal_name() == "Mr. Smith"

def test_full_name(full_name):
    assert full_name.full_name() == "Jonathan Smith"

def test_familiar_full_name(full_name):
    assert full_name.familiar_full_name() == "Jack Smith"

def test_formal_full_name(full_name):
    assert full_name.formal_full_name() == "Mr. Jonathan Smith Jr."

def test_akas(full_name):
    expected_akas = {"Jonathan", "Smith", "Jack", "Jack Smith", "Jonathan Smith", "Mr. Smith", "Mr. Jonathan Smith Jr."}
    assert full_name.akas() == expected_akas


def test_forms_preserve_spelling_provenance_and_stable_duplicate_order(full_name):
    forms = full_name.forms()
    assert forms["proper"] == "Jonathan"
    assert forms["formal"] == "Mr. Smith"
    assert forms["familiar"] == "Jack"
    assert forms["full"] == "Jonathan Smith"
    assert forms["familiar_full"] == "Jack Smith"
    full_name.aliases.update({"Johnny", "JS"})
    assert list(full_name.forms())[-2:] == ["alias:JS", "alias:Johnny"]
    assert full_name.forms()["alias:Johnny"] == "Johnny"
    assert set(full_name.forms().values()) == full_name.akas()

def test_goes_by(full_name):
    assert full_name.goes_by("Jack") is True
    assert full_name.goes_by("Johnny") is False

def test_missing_names():
    name = PersonalName()
    with pytest.raises(ValueError):
        name.familiar_name()
    with pytest.raises(ValueError):
        name.formal_name()


def test_empty_and_aliases_only_form_discovery_does_not_require_a_personal_name():
    assert PersonalName().forms() == {}
    aliases_only = PersonalName(aliases={"Nickname"})
    assert aliases_only.forms() == {"alias:Nickname": "Nickname"}
    assert aliases_only.akas() == {"Nickname"}

def test_normalize_gn():
    name = PersonalName(title="king", gender=Gender.XX)
    assert name.get_title() == "Queen"

def test_gender_flexibility():
    assert PersonalName(gender=Gender.XX).is_xx() is True
    assert PersonalName(gender="xx").is_xx() is True
    assert PersonalName(gender="XX").is_xx() is True
    assert PersonalName(gender="xy").is_xx() is False

    class OtherGender(Enum):
        MALE = "xy"
        FEMALE = "xx"

    assert PersonalName(gender=OtherGender.FEMALE).is_xx() is True
    assert PersonalName(gender=OtherGender.MALE).is_xx() is False

def test_invalid_gender():

    with pytest.raises(ValueError):
        invalid_name = PersonalName(gender="invalid")

def test_gender_in_get_title():
    name = PersonalName(title="king", gender=Gender.XY)
    assert name.get_title() == "King"
    assert name.get_title(Gender.XX) == "Queen"
    assert name.get_title("xx") == "Queen"

    with pytest.raises(ValueError):
        assert name.get_title("invalid") == "King"


@pytest.mark.parametrize(
    ("typed", "kwargs", "title", "gender", "formal"),
    [
        ("Mr. Jonathan Smith", {}, "Mr.", Gender.XY, "Mr. Smith"),
        ("Jonathan Smith", {}, "", Gender.XX, "Smith"),
        ("Agent Smith", {"titles": ["agent"]}, "Agent", Gender.XX, "Agent Smith"),
        ("Dr. Jane Smith", {}, "Dr.", Gender.XX, "Dr. Smith"),
        ("MS. Jane Smith", {}, "MS.", Gender.XX, "Ms. Smith"),
    ],
)
def test_from_full_name_usage_rule(typed, kwargs, title, gender, formal):
    """#578: a typed gendered title sets gender; no typed title means untitled."""
    name = PersonalName.from_full_name(typed, **kwargs)
    assert (name.title, name.gender, name.formal_name()) == (title, gender, formal)


def test_from_full_name_rename_inherits_only_title_and_gender(full_name):
    renamed = PersonalName.from_full_name("Bob Jones", defaults=full_name)
    assert (renamed.title, renamed.gender) == ("Mr.", Gender.XY)
    assert (renamed.nickname, renamed.suffix, renamed.middle_name) == ("", "", "")
    assert renamed.familiar_name() == "Bob"


def test_custom_titles_do_not_leak_between_parses():
    PersonalName.from_full_name("Agent Smith", titles=["agent"])
    assert PersonalName.from_full_name("Agent Smith").given_name == "Agent"


@pytest.mark.parametrize(
    ("typed", "default_title", "default_gender", "title", "gender"),
    [
        ("Ms. Jane Smith", "Mr.", Gender.XY, "Ms.", Gender.XX),
        ("Mr. John Smith", "Ms.", Gender.XX, "Mr.", Gender.XY),
        ("Dr. Jane Smith", "Mr.", Gender.XY, "Dr.", Gender.XY),
        ("Jane Smith", "Dr.", Gender.XY, "Dr.", Gender.XY),
    ],
)
def test_typed_title_precedence_over_defaults(typed, default_title, default_gender, title, gender):
    defaults = PersonalName(given_name="Old", family_name="Name", title=default_title, gender=default_gender)
    renamed = PersonalName.from_full_name(typed, defaults=defaults)
    assert (renamed.title, renamed.gender) == (title, gender)
