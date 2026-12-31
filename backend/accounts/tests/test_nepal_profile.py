from datetime import date, timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.db import connection
from rest_framework.test import APIClient

from accounts.form_options import PLACES, SOURCES
from accounts.models import EmployeeOverview, PersonalDetails, User
from accounts.nepali_dates import MONTH_LENGTHS, ad_to_bs, bs_to_ad
from accounts.personal_details_services import profile_values
from accounts.profile_fields import completion
from accounts.tests.factories import create_test_user
from accounts.tests.test_profile_workflow import COMPLETE

pytestmark = pytest.mark.django_db

URL = "/api/accounts/me/details/"
KOSHI = {
    "permanent_country": "Nepal", "permanent_province": "Koshi Province", "permanent_district": "Jhapa",
    "permanent_municipality": "Damak Municipality", "permanent_ward_no": "5",
}


@pytest.fixture
def user():
    return create_test_user(must_change_password=False)


@pytest.fixture
def client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def _save(client, values, status=200):
    response = client.put(URL, values, format="json")
    assert response.status_code == status, response.data
    return response.data


def _missing(client, **changes):
    data = _save(client, {**COMPLETE, **changes})
    return [item["field"] or item["label"] for item in data["completion"]["missing"]]


@pytest.mark.parametrize(
    ("bs", "ad"),
    [
        ("2000-01-01", "1943-04-14"),
        ("2057-09-18", "2001-01-02"),
        ("2062-01-30", "2005-05-13"),
        ("2062-02-01", "2005-05-14"),  # Many converters are a day out here.
        ("2062-02-32", "2005-06-14"),
        ("2083-01-01", "2026-04-14"),
        ("2083-09-16", "2026-12-31"),
    ],
)
def test_known_dates_convert_both_ways(bs, ad):
    assert (bs_to_ad(bs), ad_to_bs(ad)) == (ad, bs)


def test_every_day_in_the_calendar_table_converts_back():
    day, count = date(1943, 4, 14), sum(map(sum, MONTH_LENGTHS.values()))
    for _ in range(0, count, 7):
        assert bs_to_ad(ad_to_bs(day.isoformat())) == day.isoformat()
        day += timedelta(days=7)
    assert {len(lengths) for lengths in MONTH_LENGTHS.values()} == {12}
    for wrong in ("1999-12-30", "2090-01-01", "2062-01-31", "2062-13-01", "x", ""):
        assert bs_to_ad(wrong) == ""
    assert ad_to_bs("1900-01-01") == ad_to_bs("2100-01-01") == ad_to_bs("") == ""


def test_places_cover_all_of_nepal():
    districts = [name for group in PLACES.values() for name in group]
    places = [name for group in PLACES.values() for names in group.values() for name in names]
    assert list(PLACES) == [
        f"{name} Province"
        for name in ("Koshi", "Madhesh", "Bagmati", "Gandaki", "Lumbini", "Karnali", "Sudurpashchim")
    ]
    assert (len(districts), len(set(districts)), len(places)) == (77, 77, 753)
    kinds = {kind: sum(name.endswith(f" {kind}") for name in places) for kind in (
        "Sub-Metropolitan City", "Metropolitan City", "Rural Municipality", "Municipality",
    )}
    assert kinds["Metropolitan City"] == 6
    assert kinds["Sub-Metropolitan City"] == 11
    assert kinds["Rural Municipality"] == 460
    assert kinds["Municipality"] - kinds["Rural Municipality"] == 276
    assert SOURCES["countries"][0] == "Nepal" and SOURCES["nationalities"][0] == "Nepali"


def test_options_need_a_signed_in_person(client):
    data = client.get(f"{URL}options/").data
    assert data["places"]["Bagmati Province"]["Kathmandu"]
    assert data["bs_year"] >= 2083
    assert APIClient().get(f"{URL}options/").status_code == 403


def test_either_date_of_birth_fills_in_the_other(client):
    values = _save(client, {"date_of_birth_bs": "2057-09-18"})["values"]
    assert values["date_of_birth"] == "2001-01-02"
    values = _save(client, {"date_of_birth": "2005-05-14"})["values"]
    assert values["date_of_birth_bs"] == "2062-02-01"
    both = {"date_of_birth_bs": "2057-09-18", "date_of_birth": "2001-01-03"}
    assert list(_save(client, both, 400)) == ["date_of_birth"]
    assert _save(client, {"date_of_birth_bs": ""})["values"]["date_of_birth"] == ""
    assert "date_of_birth" in _save(client, {"date_of_birth_bs": "2089-01-01"}, 400)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"permanent_province": "Province 1"}, "permanent_province"),
        ({"permanent_district": "Kathmandu"}, "permanent_district"),
        ({"permanent_municipality": "Pokhara Metropolitan City"}, "permanent_municipality"),
        ({"permanent_province": ""}, "permanent_district"),
    ],
)
def test_nepal_address_parts_must_belong_together(client, changes, field):
    assert list(_save(client, {**KOSHI, **changes}, 400)) == [field]
    _save(client, KOSHI)
    # Changing one part alone is checked against what is already saved.
    assert list(_save(client, changes, 400)) == [field]


def test_foreign_address_is_free_text(client):
    abroad = {
        "permanent_country": "India", "permanent_province": "Bihar", "permanent_district": "",
        "permanent_municipality": "Patna", "permanent_ward_no": "", "temporary_same": "",
        **{key.replace("permanent", "temporary"): value for key, value in KOSHI.items()},
    }
    assert _missing(client, **abroad) == []
    assert _missing(client, **{**abroad, "permanent_province": ""}) == ["permanent_province"]


def test_same_address_follows_the_permanent_one(client):
    values = _save(client, {**KOSHI, "temporary_same": "Yes", "temporary_district": "Nowhere"})["values"]
    assert (values["temporary_district"], values["temporary_ward_no"]) == ("Jhapa", "5")
    assert _save(client, {"permanent_ward_no": "6"})["values"]["temporary_ward_no"] == "6"
    values = _save(client, {"temporary_same": "", "permanent_ward_no": "7"})["values"]
    assert values["temporary_ward_no"] == "6"


def test_identity_document_depends_on_nationality(client):
    assert _missing(client) == []
    assert _missing(client, national_id_number="") == ["national_id_number"]
    foreign = {"nationality": "Indian", "national_id_number": ""}
    assert _missing(client, **foreign) == ["passport_number", "passport_country", "passport_valid_until"]
    passport = {"passport_number": "Z123", "passport_country": "India", "passport_valid_until": "2030-01-01"}
    assert _missing(client, **foreign, **passport) == []


def test_two_emergency_contacts_are_needed_to_submit(client):
    first, second = COMPLETE["emergency_contacts"]
    assert _missing(client, emergency_contacts=[]) == ["Emergency contact 1", "Emergency contact 2"]
    assert _missing(client, emergency_contacts=[first]) == ["Emergency contact 2"]
    assert client.post(f"{URL}submit/").status_code == 409
    assert _missing(client, emergency_contacts=[first, {"name": "Ram"}]) == [
        "Emergency contact 2: Relationship", "Emergency contact 2: Primary phone number",
    ]
    assert _missing(client, emergency_contacts=[first, second, {"address": ""}]) == []


def test_unfinished_degree_needs_no_year_and_keeps_none(client):
    [degree] = COMPLETE["education"]
    assert _missing(client, education=[{**degree, "passed_year": ""}]) == ["Education 1: Passed year"]
    ongoing = {**degree, "status": "Ongoing / Pursuing", "grade": "3.8"}
    assert _missing(client, education=[ongoing]) == []
    [row] = client.get(URL).data["values"]["education"]
    assert (row["passed_year"], row["grade"]) == ("", "")
    # A degree and university outside the lists are allowed; a level is not.
    assert _missing(client, education=[{**degree, "degree_name": "BHM", "university": "IGNOU"}]) == []
    _save(client, {"education": [{**degree, "level": "Masters"}]}, 400)
    # A new row that only holds the default country is not an entry.
    assert _missing(client, education=[degree, {"country": "Nepal"}]) == []


OLD_PERSONAL = {
    "religion": "Hindu", "ethnicity": "Gopali", "gender": "Prefer not to say",
    "emergency_name": "Sita", "emergency_relation": "mother", "emergency_mobile": "9800000001",
    "emergency_telephone": "",
    "permanent_street": "Balkumari", "permanent_house_no": "12", "permanent_ward_no": "03",
    "permanent_municipality": "madhyapur thimi", "permanent_district": "bhaktapur",
    "permanent_province": "3", "permanent_country": "nepal",
    "temporary_municipality": "Thimi VDC", "temporary_district": "Somewhere", "temporary_province": "Bagmati",
    "education": [
        {"level": "Masters", "degree_name": "MBS", "faculty": "Finance", "specialization": "Banking",
         "university": "TU", "country": "Nepal", "grade": "3.5", "division": "First", "passed_year": "2022"},
        {"level": "High School", "faculty": "Management", "passed_year": "2070"},
    ],
}


def test_migration_carries_old_answers_over_without_losing_any(client, user):
    PersonalDetails.objects.create(user=user, status="approved", data=OLD_PERSONAL)
    EmployeeOverview.objects.create(user=user, data={"citizenship_issue_place": "Kavre", "pan_number": "123456789"})
    migration = import_module("accounts.migrations.0016_nepal_profile_fields")
    for _ in range(2):  # Running it again changes nothing.
        migration.convert_saved_profiles(apps, SimpleNamespace(connection=connection))
    details = PersonalDetails.objects.get(user=user)
    data = details.data
    assert details.status == "approved"
    assert data["emergency_contacts"] == [
        {"name": "Sita", "relation": "Mother", "phone": "9800000001", "alternate_phone": "", "address": ""}
    ]
    assert {key: value for key, value in data.items() if key.startswith("permanent_")} == {
        "permanent_street": "Balkumari, House no. 12", "permanent_ward_no": "3",
        "permanent_municipality": "Madhyapur Thimi Municipality", "permanent_district": "Bhaktapur",
        "permanent_province": "Bagmati Province", "permanent_country": "Nepal",
    }
    assert (data["religion"], data["ethnicity"]) == ("Hinduism", "Gopali")
    assert (data["temporary_district"], data["temporary_municipality"]) == ("Somewhere", "Thimi VDC")
    first, second = data["education"]
    assert (first["level"], first["faculty"], first["specialization"]) == ("Master's", "", "Finance, Banking")
    assert (first["grade"], first["passed_year"], first["status"]) == ("3.5, First", "2079", "Completed")
    assert (second["level"], second["faculty"], second["passed_year"]) == ("High School / +2", "Management", "2070")
    assert EmployeeOverview.objects.get(user=user).data == {
        "citizenship_issue_place": "Kavrepalanchok", "pan_number": "123456789",
    }

    # Old answers outside the lists can be saved again, but must be replaced before submitting.
    values = client.get(URL).data["values"]
    saved = _save(client, {**values, "first_name": "Asha"})
    missing = [item["field"] for item in saved["completion"]["missing"]]
    assert {"gender", "temporary_district"} <= set(missing)
    assert saved["values"]["ethnicity"] == "Gopali"
    assert _save(client, {"ethnicity": "Newar"})["values"]["ethnicity"] == "Newar"
    _save(client, {"ethnicity": "Gopali"}, 400)


def test_an_empty_profile_reports_what_is_missing():
    user = User.objects.get(pk=create_test_user(must_change_password=False).pk)
    fields = {item["field"] for item in completion(profile_values(user))["missing"]}
    assert {"nationality", "national_id_number", "permanent_district", "temporary_ward_no"} <= fields
    assert "passport_number" not in fields
