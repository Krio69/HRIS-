import pytest
from rest_framework.test import APIClient

from accounts.models import PersonalDetails
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent

pytestmark = pytest.mark.django_db

URL = "/api/accounts/me/details/"
VALUES = {
    "first_name": "Asha",
    "last_name": "Person",
    "personal_email": "asha.home@example.test",
    "contact_number": "+977 9800000000",
    "address": "Kathmandu",
    "about": "Finance intern",
}


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_user_fills_views_and_edits_own_details():
    user = create_test_user(first_name="Old", must_change_password=False)
    client = _client(user)
    first = client.get(URL).data
    assert first["saved"] is False
    assert first["status"] == "not_started"
    assert first["values"]["first_name"] == "Old"
    assert first["organization_email"] == user.email

    saved = client.put(URL, VALUES, format="json")
    assert saved.status_code == 200
    assert (saved.data["saved"], saved.data["status"]) == (True, "draft")
    assert VALUES.items() <= saved.data["values"].items()
    user.refresh_from_db()
    assert user.get_full_name() == "Asha Person"

    assert client.put(URL, {**VALUES, "address": "Lalitpur"}, format="json").status_code == 200
    assert client.get(URL).data["values"]["address"] == "Lalitpur"
    assert PersonalDetails.objects.count() == 1


def test_login_email_cannot_be_changed():
    user = create_test_user(must_change_password=False)
    original = user.email
    payload = {**VALUES, "organization_email": "new@example.test", "email": "new@example.test"}
    assert _client(user).put(URL, payload, format="json").status_code == 200
    user.refresh_from_db()
    assert (user.email, user.username) == (original, original)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("first_name", " "),
        ("personal_email", "wrong"),
        ("contact_number", "call me"),
        ("date_of_birth", "31/12/2000"),
        ("date_of_birth", "2999-01-01"),
        ("date_of_birth_bs", "2058-13-01"),
        ("date_of_birth_bs", "2062-01-31"),  # Baisakh 2062 had 30 days.
        ("nationality", "Atlantean"),
        ("temporary_same", "maybe"),
        ("national_id_number", "12345"),
        ("permanent_ward_no", "36"),
        ("emergency_contacts", [{"name": "Sita", "relation": "Neighbour"}]),
        ("education", [{"passed_year": "2999"}]),
        ("gender", "Unlisted"),
        ("children_count", "-1"),
        ("pan_number", "12345"),
        ("nmb_account_number", "<script>"),
        ("religion", "x" * 61),
        ("religion", {"nested": "value"}),
        ("education", "not a list"),
        ("education", [{"passed_year": "20"}]),
        ("education", [{"level": "Master's"}] * 21),
        ("experience", [{"from_date": "2024-02-01", "to_date": "2024-01-01"}]),
    ],
)
def test_invalid_values_save_nothing(field, value):
    user = create_test_user(must_change_password=False)
    response = _client(user).put(URL, {**VALUES, field: value}, format="json")
    assert response.status_code == 400
    assert list(response.data) == [field]
    assert not PersonalDetails.objects.exists()


def test_document_expiry_must_follow_the_saved_issue_date():
    client = _client(create_test_user(must_change_password=False))
    assert client.put(URL, {"passport_issue_date": "2024-01-01"}, format="json").status_code == 200
    response = client.put(URL, {"passport_valid_until": "2023-01-01"}, format="json")
    assert response.status_code == 400
    assert "passport_valid_until" in response.data


def test_details_are_private_to_their_owner():
    owner = create_test_user(must_change_password=False)
    _client(owner).put(URL, VALUES, format="json")
    other = create_test_user(must_change_password=False)
    data = _client(other).get(URL, {"user": owner.pk, "user_id": owner.pk}).data
    assert data["saved"] is False
    assert data["values"]["address"] == ""
    assert APIClient().get(URL).status_code == 403
    assert _client(create_test_user()).put(URL, VALUES, format="json").status_code == 403


def test_audit_names_changed_fields_without_private_values():
    user = create_test_user(must_change_password=False)
    client = _client(user)
    client.put(URL, {**VALUES, "pan_number": "123456789"}, format="json")
    client.put(URL, {**VALUES, "pan_number": "123456789"}, format="json")
    event = AuditEvent.objects.get(action="account.personal_details_saved")
    assert set(event.details["changed_fields"]) == {*VALUES, "pan_number"}
    assert "asha.home" not in str(event.details)
    assert "123456789" not in str(event.details)
