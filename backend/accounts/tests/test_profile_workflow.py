import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from accounts.models import EmployeeOverview, EmployeeProfile, PersonalDetails, User
from accounts.profile_fields import ENTRY_SECTIONS, FIELDS
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent
from notifications.models import Notification
from organisation.models import Department, Designation

pytestmark = pytest.mark.django_db

MINE = "/api/accounts/me/details/"
SUBMIT = "/api/accounts/me/details/submit/"
PROFILES = "/api/accounts/profiles/"
PAN = "123456789"
ACCOUNT = "0011223344556677"
COMPLETE = {
    "first_name": "Asha", "last_name": "Person",
    "date_of_birth": "2000-01-02", "gender": "Female",
    "father_first_name": "Ram", "father_last_name": "Person",
    "mother_first_name": "Sita", "mother_last_name": "Person",
    "grandfather_first_name": "Hari", "grandfather_last_name": "Person",
    "nationality": "Nepali",
    "permanent_country": "Nepal", "permanent_province": "Bagmati Province",
    "permanent_district": "Bhaktapur", "permanent_municipality": "Madhyapur Thimi Municipality",
    "permanent_ward_no": "3", "temporary_same": "Yes",
    "contact_number": "9800000000", "personal_email": "asha.home@example.test",
    "emergency_contacts": [
        {"name": "Sita Person", "relation": "Mother", "phone": "9800000001"},
        {"name": "Ram Person", "relation": "Father", "phone": "9800000002", "address": "Thimi"},
    ],
    "national_id_number": "123-456-789-0",
    "citizenship_number": "27-01-70-00001",
    "education": [
        {
            "level": "Bachelor's", "degree_name": "BBS", "faculty": "Management",
            "institution": "Shanker Dev Campus", "university": "Tribhuvan University (TU)",
            "country": "Nepal", "status": "Completed", "passed_year": "2079",
        }
    ],
    "training": [
        {"title": "Tax", "institute": "NRS", "from_date": "2024-01-01", "to_date": "2024-01-03"}
    ],
    "address": "Thimi, Bhaktapur", "pan_number": PAN, "nmb_account_number": ACCOUNT,
}


def _client(user):
    client = APIClient()
    client.force_authenticate(User.objects.get(pk=user.pk))
    return client


def _user(group="Employee", **fields):
    user = create_test_user(must_change_password=False, **fields)
    EmployeeProfile.objects.create(user=user)
    if group:
        user.groups.add(Group.objects.get(name=group))
    return user


@pytest.fixture
def employee():
    return _user(first_name="Asha", last_name="Person")


@pytest.fixture
def hr():
    return _user("HR Administrator", first_name="Hema")


def _submit(employee):
    client = _client(employee)
    assert client.put(MINE, COMPLETE, format="json").status_code == 200
    response = client.post(SUBMIT)
    assert response.status_code == 200, response.data
    return response.data


def _review(user, employee, submitted_at, decision="approve", note=""):
    return _client(user).post(
        f"{PROFILES}{employee.pk}/review/",
        {"decision": decision, "note": note, "submitted_at": submitted_at},
        format="json",
    )


def test_the_form_covers_every_workbook_field_and_no_password():
    people = [f"{p}_{n}_name" for p in ("father", "mother", "grandfather", "spouse") for n in ("first", "middle", "last")]
    places = [
        f"{p}_{n}" for p in ("temporary", "permanent")
        for n in ("street", "ward_no", "municipality", "district", "province", "country")
    ]
    documents = [
        f"{p}_{n}" for p in ("passport", "driving_license")
        for n in ("number", "issue_place", "issue_date", "valid_until")
    ]
    expected = {
        *people, *places, *documents,
        "first_name", "middle_name", "last_name", "date_of_birth", "date_of_birth_bs",
        "marriage_anniversary", "blood_group", "gender", "religion", "ethnicity", "children_count",
        "mother_tongue", "other_languages", "contact_number", "personal_telephone", "personal_email",
        "official_mobile", "official_telephone", "citizenship_number", "citizenship_issue_place",
        "citizenship_issue_date", "address", "pan_number", "nmb_account_holder",
        "nmb_account_number", "nmb_branch", "other_account_holder", "other_account_number",
        "other_bank_name", "other_bank_branch",
    }
    assert expected <= set(FIELDS)
    rows = {name: {field["name"] for field in section["fields"]} for name, section in ENTRY_SECTIONS.items()}
    assert rows["education"] == {
        "level", "degree_name", "faculty", "specialization", "institution", "university", "country",
        "status", "passed_year", "grade",
    }
    assert rows["emergency_contacts"] == {"name", "relation", "phone", "alternate_phone", "address"}
    assert rows["experience"] == {
        "from_date", "to_date", "position", "organization", "employer_address", "leaving_reason",
    }
    assert rows["training"] == {"from_date", "to_date", "total_days", "title", "institute", "address", "venue"}
    assert not [name for name in FIELDS if "password" in name]


def test_draft_is_kept_and_cannot_be_submitted_until_complete(employee):
    client = _client(employee)
    assert client.post(SUBMIT).status_code == 409
    draft = client.put(MINE, {"religion": "Hinduism"}, format="json").data
    assert draft["status"] == "draft"
    assert 0 < draft["completion"]["percent"] < 100
    assert "father_first_name" in [item["field"] for item in draft["completion"]["missing"]]

    refused = client.post(SUBMIT)
    assert refused.status_code == 409
    assert "missing required" in refused.data["detail"]
    later = client.get(MINE).data
    assert (later["status"], later["values"]["religion"]) == ("draft", "Hinduism")


def test_submit_correct_and_approve_workflow(employee, hr):
    first = _submit(employee)
    assert (first["status"], first["completion"]["percent"]) == ("submitted", 100)
    assert first["values"]["training"][0]["total_days"] == "3"
    assert Notification.objects.get(event="profile_submitted").recipient == hr

    assert _review(hr, employee, first["submitted_at"], "request_changes", " ").status_code == 409
    returned = _review(hr, employee, first["submitted_at"], "request_changes", "Check your ward number")
    assert returned.data["status"] == "changes_requested"
    client = _client(employee)
    assert client.get(MINE).data["hr_note"] == "Check your ward number"

    # Saving part of a correction keeps the request and its message in place.
    partial = client.put(MINE, {"permanent_street": "Balkumari"}, format="json").data
    assert (partial["status"], partial["hr_note"]) == ("changes_requested", "Check your ward number")

    second = client.post(SUBMIT).data
    assert _review(hr, employee, first["submitted_at"]).status_code == 409
    approved = _review(hr, employee, second["submitted_at"])
    assert (approved.data["status"], approved.data["hr_note"]) == ("approved", "")
    assert Notification.objects.filter(event="profile_reviewed", recipient=employee).count() == 2

    # Nothing changed, so approval stands; a real change needs a new review.
    assert client.put(MINE, COMPLETE, format="json").data["status"] == "approved"
    assert client.put(MINE, {"religion": "Kirat"}, format="json").data["status"] == "draft"
    assert _review(hr, employee, second["submitted_at"]).status_code == 409


def test_sensitive_values_are_stored_apart_from_personal_details(employee):
    _submit(employee)
    assert PAN not in str(PersonalDetails.objects.get(user=employee).data)
    assert EmployeeOverview.objects.get(user=employee).data["pan_number"] == PAN


@pytest.mark.parametrize("group", [None, "Employee", "Supervisor", "Department Head"])
def test_other_roles_cannot_reach_any_profile_api(employee, group):
    submitted = _submit(employee)
    client = _client(_user(group))
    url = f"{PROFILES}{employee.pk}/"
    assert client.get(PROFILES).status_code == 403
    assert client.get(url).status_code == 403
    assert client.get(f"{url}history/").status_code == 403
    assert client.patch(f"{url}employment/", {"employee_id": "X"}, format="json").status_code == 403
    assert _review(_user(group), employee, submitted["submitted_at"]).status_code == 403
    assert APIClient().get(url).status_code == 403


def test_viewer_without_sensitive_permission_gets_no_sensitive_values(employee):
    from accounts.role_services import _permission_objects

    _submit(employee)
    viewer = _user(None)
    viewer.user_permissions.add(*_permission_objects({"profiles.view"}))
    response = _client(viewer).get(f"{PROFILES}{employee.pk}/")
    assert response.data["sensitive_hidden"] is True
    assert response.data["values"]["father_first_name"] == "Ram"
    body = response.content.decode()
    for secret in (PAN, ACCOUNT, COMPLETE["national_id_number"]):
        assert secret not in body
    assert _review(viewer, employee, "2026-01-01T00:00:00Z").status_code == 403


def test_hr_sees_sensitive_values_uncached(employee, hr):
    _submit(employee)
    response = _client(hr).get(f"{PROFILES}{employee.pk}/")
    assert response.data["values"]["nmb_account_number"] == ACCOUNT
    assert response["Cache-Control"] == "private, no-store"


def test_employee_cannot_change_employment_information(employee):
    payload = {"employee_id": "NRS-1", "employment_status": "permanent", "started_on": "2020-01-01", "status": "approved"}
    response = _client(employee).put(MINE, payload, format="json")
    assert response.data["status"] == "draft"
    assert response.data["employment"]["employee_id"] == ""
    profile = EmployeeProfile.objects.get(user=employee)
    assert (profile.employee_id, profile.employment_status, profile.started_on) == (None, "", None)


def test_hr_updates_employment_with_audited_changes(employee, hr):
    url = f"{PROFILES}{employee.pk}/employment/"
    changes = {
        "employee_id": "NRS-001",
        "department": Department.objects.create(name="Audit Test").pk,
        "designation": Designation.objects.create(name="Associate Test").pk,
        "started_on": "2026-01-05",
        "employment_status": "probation",
    }
    response = _client(hr).patch(url, changes, format="json")
    assert response.status_code == 200
    assert response.data["employment"]["department"]["name"] == "Audit Test"
    assert _client(employee).get(MINE).data["employment"]["employment_status_label"] == "Probation"
    event = AuditEvent.objects.get(action="profile.employment_updated")
    assert event.details["changes"]["employee_id"] == {"from": "", "to": "NRS-001"}

    other = _user()
    duplicate = _client(hr).patch(f"{PROFILES}{other.pk}/employment/", {"employee_id": "nrs-001"}, format="json")
    assert duplicate.status_code == 400
    assert _client(hr).patch(url, {"employee_id": "", "started_on": None}, format="json").status_code == 200
    assert EmployeeProfile.objects.get(user=employee).employee_id is None


def test_hr_cannot_approve_or_edit_their_own_employment(hr):
    submitted = _submit(hr)
    assert _review(hr, hr, submitted["submitted_at"]).status_code == 403
    own = f"{PROFILES}{hr.pk}/employment/"
    assert _client(hr).patch(own, {"employee_id": "A"}, format="json").status_code == 403


def test_search_status_filter_and_history(employee, hr):
    _submit(employee)
    client = _client(hr)
    rows = client.get(PROFILES, {"search": "asha person", "status": "submitted"}).data["results"]
    assert [(row["id"], row["percent"]) for row in rows] == [(employee.pk, 100)]
    assert client.get(PROFILES, {"search": "asha", "status": "approved"}).data["results"] == []
    assert hr.pk in [row["id"] for row in client.get(PROFILES, {"status": "not_started"}).data["results"]]
    assert client.get(PROFILES, {"status": "bogus"}).status_code == 400

    history = client.get(f"{PROFILES}{employee.pk}/history/")
    assert [item["action"] for item in history.data] == ["Submitted for review", "Profile information saved"]
    assert "PAN information: PAN" in history.data[1]["changed_fields"]
    assert PAN not in history.content.decode()
    assert client.get(f"{PROFILES}999999/").status_code == 404
