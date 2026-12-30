"""Every field of the two reference workbooks in docs/reference-forms/.

This list is the single definition used for validation, storage, completion and the
form itself, so the API and the interface cannot drift apart. The workbook's "Office
Mail Password" is deliberately left out: passwords are never stored in a profile.
"""
import re
from datetime import date

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

# Fields that already have their own database column.
USER_COLUMNS = ("first_name", "last_name")
DETAIL_COLUMNS = ("personal_email", "contact_number", "address", "about")

MAX_ENTRIES = 20
PATTERNS = {
    "phone": (r"\+?[0-9][0-9 ()-]{5,28}[0-9]", "Enter a valid contact number, such as +977 98XXXXXXXX."),
    "bs_date": (
        r"(19[7-9]\d|20\d\d)-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[0-2])",
        "Enter the Nepali (BS) date as YYYY-MM-DD.",
    ),
    "pan": (r"\d{9}", "Enter the 9-digit PAN."),
    "account": (r"[A-Za-z0-9][A-Za-z0-9 -]{4,33}", "Enter a valid account number."),
}
BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
GENDERS = ("Male", "Female", "Other", "Prefer not to say")
EDUCATION_LEVELS = ("Masters", "Bachelors", "High School", "Secondary School", "Other")


def _field(name, label, type="text", *, group="", required=False, max_length=150, choices=()):
    return {
        "name": name,
        "label": label,
        "type": type,
        "group": group,
        "required": required,
        "max_length": max_length,
        "choices": list(choices),
    }


def _person(prefix, group, *, required=False):
    start = f"{prefix}_" if prefix else ""
    return [
        _field(f"{start}first_name", "First name", group=group, required=required),
        _field(f"{start}middle_name", "Middle name", group=group),
        _field(f"{start}last_name", "Last name", group=group, required=required),
    ]


def _address(prefix, group):
    return [
        _field(f"{prefix}_street", "Street / tole", group=group),
        _field(f"{prefix}_house_no", "House no.", group=group, max_length=30),
        _field(f"{prefix}_ward_no", "Ward no.", group=group, max_length=10),
        _field(f"{prefix}_municipality", "VDC / municipality", group=group, required=True),
        _field(f"{prefix}_district", "District", group=group, required=True),
        _field(f"{prefix}_province", "Province no.", group=group, max_length=60),
        _field(f"{prefix}_country", "Country", group=group, required=True, max_length=60),
    ]


def _document(prefix, group):
    return [
        _field(f"{prefix}_number", "ID number", group=group, max_length=60),
        _field(f"{prefix}_issue_place", "Place of issue", group=group),
        _field(f"{prefix}_issue_date", "Issue date", "date", group=group),
        _field(f"{prefix}_valid_until", "Valid up to", "date", group=group),
    ]


def _section(id, title, icon, area, fields=(), *, entries="", note="", sensitive=False):
    return {
        "id": id,
        "title": title,
        "icon": icon,
        "area": area,
        "note": note,
        "sensitive": sensitive,
        # Name of the list this section edits, or "" for a section of single fields.
        "entries": entries,
        "fields": list(fields),
    }


SECTIONS = (
    _section(
        "personal", "Personal information", "user", "personal",
        [
            *_person("", "Employee's name", required=True),
            _field("date_of_birth", "Date of birth (AD)", "date", group="About you", required=True),
            _field("date_of_birth_bs", "Date of birth (BS)", "bs_date", group="About you", max_length=10),
            _field("gender", "Gender", "choice", group="About you", required=True, choices=GENDERS),
            _field("blood_group", "Blood group", "choice", group="About you", choices=BLOOD_GROUPS),
            _field("religion", "Religion", group="About you", max_length=60),
            _field("ethnicity", "Ethnicity", group="About you", max_length=60),
            _field("mother_tongue", "Mother tongue", group="About you", max_length=60),
            _field("other_languages", "Other languages (speaking / reading / writing)", group="About you", max_length=300),
            _field("about", "Basic information about you", "textarea", group="About you", max_length=1000),
        ],
        note="Use the same spelling as your citizenship certificate or passport.",
    ),
    _section(
        "family", "Family information", "users", "personal",
        [
            *_person("father", "Father's name", required=True),
            *_person("mother", "Mother's name", required=True),
            *_person("grandfather", "Grandfather's name", required=True),
            *_person("spouse", "Spouse's name"),
            _field("marriage_anniversary", "Marriage anniversary (AD)", "date", group="Family details"),
            _field("children_count", "No. of children", "number", group="Family details"),
        ],
    ),
    _section(
        "address", "Address", "home", "personal",
        [*_address("temporary", "Temporary address"), *_address("permanent", "Permanent address")],
        note="Use the same spelling as your citizenship certificate or passport.",
    ),
    _section(
        "contact", "Personal and official contact", "phone", "personal",
        [
            _field("contact_number", "Mobile no.", "phone", group="Personal contact", required=True, max_length=30),
            _field("personal_telephone", "Telephone no.", "phone", group="Personal contact", max_length=30),
            _field("personal_email", "Personal email", "email", group="Personal contact", required=True, max_length=254),
            _field("official_mobile", "Mobile no.", "phone", group="Official contact", max_length=30),
            _field("official_telephone", "Telephone no.", "phone", group="Official contact", max_length=30),
        ],
    ),
    _section(
        "emergency", "Emergency contact", "alert", "personal",
        [
            _field("emergency_name", "Contact name", required=True),
            _field("emergency_relation", "Relation", required=True, max_length=60),
            _field("emergency_mobile", "Mobile no.", "phone", required=True, max_length=30),
            _field("emergency_telephone", "Telephone no.", "phone", max_length=30),
        ],
    ),
    _section(
        "identification", "Identification documents", "shield", "personal",
        [
            *_document("citizenship", "Citizenship"),
            *_document("passport", "Passport"),
            *_document("driving_license", "Driving license"),
        ],
        note="At least one document number is required.",
        sensitive=True,
    ),
    _section(
        "education", "Education", "award", "personal",
        [
            _field("level", "Academic qualification", "choice", required=True, choices=EDUCATION_LEVELS),
            _field("degree_name", "Degree name", required=True),
            _field("faculty", "Faculty"),
            _field("specialization", "Specialization"),
            _field("university", "University / board", required=True),
            _field("country", "Country", max_length=60),
            _field("grade", "Grade", max_length=30),
            _field("division", "Division", max_length=30),
            _field("passed_year", "Passed year", "year", required=True),
        ],
        entries="education",
        note="Add at least one qualification. Degrees earned outside Nepal need an equivalence certificate.",
    ),
    _section(
        "experience", "Work experience", "briefcase", "personal",
        [
            _field("from_date", "From", "date", required=True),
            _field("to_date", "To", "date"),
            _field("position", "Position / job title", required=True),
            _field("organization", "Organization", required=True),
            _field("employer_address", "Employer's address", max_length=300),
            _field("leaving_reason", "Reason for leaving", max_length=300),
        ],
        entries="experience",
        note="Add your past employment, if any. Submit copies of your experience or release letters to HR.",
    ),
    _section(
        "training", "Training details", "target", "personal",
        [
            _field("from_date", "From", "date"),
            _field("to_date", "To", "date"),
            _field("total_days", "Total days", "number"),
            _field("title", "Training title", required=True),
            _field("institute", "Institute", required=True),
            _field("address", "Address", max_length=300),
            _field("venue", "Venue"),
        ],
        entries="training",
        note="Add completed training, if any. Submit copies of the certificates to HR.",
    ),
    _section(
        "overview", "Current address", "home", "overview",
        [_field("address", "Current address", required=True, max_length=300)],
    ),
    _section(
        "finance", "PAN and bank details", "file", "overview",
        [
            _field("pan_number", "PAN", "pan", group="PAN information", max_length=9),
            _field("nmb_account_holder", "Account holder name", group="NMB bank account"),
            _field("nmb_account_number", "Account number", "account", group="NMB bank account", max_length=34),
            _field("nmb_branch", "Branch address", group="NMB bank account"),
            _field("other_account_holder", "Account holder name", group="Other bank account"),
            _field("other_account_number", "Account number", "account", group="Other bank account", max_length=34),
            _field("other_bank_name", "Bank name", group="Other bank account"),
            _field("other_bank_branch", "Branch address", group="Other bank account"),
        ],
        note="Visible only to you and authorized HR staff.",
        sensitive=True,
    ),
)

ENTRY_SECTIONS = {section["entries"]: section for section in SECTIONS if section["entries"]}
FIELDS = {
    field["name"]: field for section in SECTIONS if not section["entries"] for field in section["fields"]
}
SENSITIVE_FIELDS = frozenset(
    field["name"] for section in SECTIONS if section["sensitive"] for field in section["fields"]
)
ALL_NAMES = (*FIELDS, *ENTRY_SECTIONS)
ID_NUMBERS = ("citizenship_number", "passport_number", "driving_license_number")
# (earlier, later, message for the later field)
DATE_ORDER = tuple(
    (f"{prefix}_issue_date", f"{prefix}_valid_until", "The expiry date must be after the issue date.")
    for prefix in ("citizenship", "passport", "driving_license")
)


def _clean_value(field: dict, value) -> str:
    """Return one value as normalized text, or raise ValidationError. Blank is allowed."""
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValidationError("Enter a valid value.")
    value = str(value).strip()
    if not value:
        return ""
    if "\x00" in value:
        raise ValidationError("Null characters are not allowed.")
    if len(value) > field["max_length"]:
        raise ValidationError(f"Use at most {field['max_length']} characters.")

    kind = field["type"]
    if kind == "email":
        validate_email(value)
    elif kind == "choice" and value not in field["choices"]:
        raise ValidationError("Choose one of the listed options.")
    elif kind == "date":
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError as error:
            raise ValidationError("Enter a valid date.") from error
    elif kind == "number":
        if not re.fullmatch(r"[0-9]{1,4}", value):
            raise ValidationError("Enter a whole number.")
        return str(int(value))
    elif kind == "year" and not re.fullmatch(r"(19[4-9]|20[0-9])[0-9]", value):
        raise ValidationError("Enter a four-digit year.")
    elif kind in PATTERNS:
        pattern, message = PATTERNS[kind]
        if not re.fullmatch(pattern, value, re.ASCII):
            raise ValidationError(message)
    return value


def _clean_entries(section: dict, entries) -> tuple[list[dict], list[str]]:
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return [], ["Enter a list of entries."]
    if len(entries) > MAX_ENTRIES:
        return [], [f"Add at most {MAX_ENTRIES} entries."]
    cleaned, errors = [], []
    for position, entry in enumerate(entries, start=1):
        row = {}
        for field in section["fields"]:
            try:
                row[field["name"]] = _clean_value(field, entry.get(field["name"]))
            except ValidationError as error:
                errors.append(f"Entry {position}, {field['label']}: {error.messages[0]}")
        start, end = row.get("from_date"), row.get("to_date")
        if start and end:
            if start > end:
                errors.append(f"Entry {position}, To: The end date cannot be before the start date.")
            elif "total_days" in row and not row["total_days"]:
                row["total_days"] = str((date.fromisoformat(end) - date.fromisoformat(start)).days + 1)
        if any(row.values()):
            cleaned.append(row)
    return cleaned, errors


def clean_values(submitted: dict, current: dict) -> dict:
    """Validate the submitted fields only, so a partly completed draft can be saved.

    Unknown names, including HR-controlled ones, are ignored.
    """
    values, errors = {}, {}
    for name in ALL_NAMES:
        if name not in submitted:
            continue
        if name in ENTRY_SECTIONS:
            values[name], messages = _clean_entries(ENTRY_SECTIONS[name], submitted[name])
            if messages:
                errors[name] = messages
            continue
        try:
            values[name] = _clean_value(FIELDS[name], submitted[name])
        except ValidationError as error:
            errors[name] = error.messages

    if values.get("first_name") == "" and "first_name" not in errors:
        errors["first_name"] = ["Enter your first name."]
    if values.get("date_of_birth", "") >= timezone.localdate().isoformat():
        errors["date_of_birth"] = ["The date of birth must be in the past."]
    merged = {**current, **values}
    for earlier, later, message in DATE_ORDER:
        if later not in errors and merged[earlier] and merged[later] and merged[later] <= merged[earlier]:
            errors[later] = [message]
    if errors:
        raise ValidationError(errors)
    return values


def completion(values: dict) -> dict:
    """Report progress over the required fields and name the ones still missing."""
    required, missing = 0, []

    def check(present, section, label, field=""):
        nonlocal required
        required += 1
        if not present:
            missing.append(
                {"section": section["id"], "section_title": section["title"], "field": field, "label": label}
            )

    for section in SECTIONS:
        if section["entries"]:
            rows = values[section["entries"]]
            if section["id"] == "education":
                check(rows, section, "At least one qualification")
            for position, row in enumerate(rows, start=1):
                for field in section["fields"]:
                    if field["required"]:
                        check(row.get(field["name"]), section, f"Entry {position}: {field['label']}")
            continue
        for field in section["fields"]:
            if field["required"]:
                label = f"{field['group']}: {field['label']}" if field["group"] else field["label"]
                check(values[field["name"]], section, label, field["name"])
        if section["id"] == "identification":
            check(any(values[name] for name in ID_NUMBERS), section, "At least one document number")

    done = required - len(missing)
    return {
        "percent": done * 100 // required,
        "completed": done,
        "required": required,
        "missing": missing,
    }
