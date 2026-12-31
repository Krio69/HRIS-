"""Every field of the employee profile, from docs/reference-forms/ and Nepal HR practice.

This list is the single definition used for validation, storage, completion and the
form itself, so the API and the interface cannot drift apart. The workbook's "Office
Mail Password" is deliberately left out: passwords are never stored in a profile.
"""
import re
from datetime import date

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

from accounts.form_options import DISTRICTS, NEPAL, NEPALI, PLACES, SOURCES
from accounts.nepali_dates import ad_to_bs, bs_to_ad, current_bs_year

# Fields that already have their own database column.
USER_COLUMNS = ("first_name", "last_name")
DETAIL_COLUMNS = ("personal_email", "contact_number", "address", "about")

MAX_ENTRIES = 20
PATTERNS = {
    "phone": (r"\+?[0-9][0-9 ()-]{5,28}[0-9]", "Enter a valid contact number, such as +977 98XXXXXXXX."),
    "national_id": (
        r"[0-9](?:[ -]?[0-9]){9,14}",
        "Enter the National Identity Card number using digits, such as 123-456-789-0.",
    ),
    "pan": (r"\d{9}", "Enter the 9-digit PAN."),
    "account": (r"[A-Za-z0-9][A-Za-z0-9 -]{4,33}", "Enter a valid account number."),
}
GENDERS = ("Male", "Female", "Other")
MARITAL_STATUSES = ("Single", "Married", "Divorced", "Widowed")
BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
RELIGIONS = (
    "Hinduism", "Buddhism", "Islam", "Kirat", "Christianity", "Prakriti", "Bon", "Jainism",
    "Sikhism", "Other",
)
ETHNICITIES = (
    "Brahmin / Hill Brahmin", "Chhetri", "Newar", "Tamang", "Magar", "Tharu", "Rai", "Limbu",
    "Gurung", "Sherpa", "Madhesi", "Dalit", "Muslim", "Thakuri", "Sanyasi / Dashnami", "Other",
)
RELATIONSHIPS = (
    "Father", "Mother", "Spouse", "Son", "Daughter", "Brother", "Sister", "Uncle", "Aunt",
    "Guardian", "Friend", "Other",
)
EDUCATION_LEVELS = ("High School / +2", "Diploma", "Bachelor's", "Master's", "MPhil", "PhD", "Other")
DEGREES = (
    "SEE / SLC", "+2 Science", "+2 Management", "BSc. CSIT", "BCA", "BIT", "BE Computer", "BE Civil",
    "BBA", "BBS", "MBA", "MBS", "MSc", "Other",
)
FACULTIES = (
    "Science & Technology", "Management", "Humanities & Social Sciences", "Engineering", "Education",
    "Law", "Medicine & Health Sciences", "Agriculture & Forestry", "Other",
)
UNIVERSITIES = (
    "Tribhuvan University (TU)", "Kathmandu University (KU)", "Pokhara University (PU)",
    "Purbanchal University", "Mid-West University", "Far-Western University",
    "National Examinations Board (NEB)", "CTEVT", "CBSE", "Cambridge / A-Levels", "Other",
)
ONGOING = "Ongoing / Pursuing"
EDUCATION_STATUSES = ("Completed", ONGOING)
NOT_ONGOING = {"field": "status", "not_in": [ONGOING]}
YES = "Yes"
WARDS = tuple(str(number) for number in range(1, 36))
MIN_EMERGENCY_CONTACTS = 2

# Conditions on another field. A blank country or nationality counts as Nepal.
IS_NEPALI = {"field": "nationality", "in": ["", NEPALI]}
IS_FOREIGN = {"field": "nationality", "not_in": ["", NEPALI]}


def _field(
    name, label, type="text", *, group="", required=False, max_length=150, choices=(), source="",
    default="", visible_if=(), required_if=None, linked="", collapsed_if=None,
):
    """Describe one field for both the API and the form.

    Types "select" and "search" accept listed values only; "suggest" also accepts others.
    source names a list in form_options; linked names the same date in the other calendar.
    A field is shown, and can be required, only while every visible_if condition holds.
    """
    return {
        "name": name,
        "label": label,
        "type": type,
        "group": group,
        "required": required,
        "max_length": max_length,
        "choices": list(choices),
        "source": source,
        "default": default,
        "visible_if": list(visible_if),
        "required_if": required_if,
        "linked": linked,
        "collapsed_if": collapsed_if,
    }


def _person(prefix, group, *, required=False):
    start = f"{prefix}_" if prefix else ""
    return [
        _field(f"{start}first_name", "First name", group=group, required=required),
        _field(f"{start}middle_name", "Middle name", group=group),
        _field(f"{start}last_name", "Last name", group=group, required=required),
    ]


def _address(prefix, group, *, visible_if=()):
    in_nepal = {"field": f"{prefix}_country", "in": ["", NEPAL]}
    shown = {"group": group, "visible_if": visible_if}
    return [
        _field(f"{prefix}_country", "Country", "search", source="countries", default=NEPAL, required=True, **shown),
        _field(f"{prefix}_province", "Province", "province", required=True, **shown),
        _field(f"{prefix}_district", "District", "district", required_if=in_nepal, **shown),
        _field(f"{prefix}_municipality", "Municipality / VDC (Palika)", "municipality", required=True, **shown),
        _field(
            f"{prefix}_ward_no", "Ward no.", "select", group=group, required=True, choices=WARDS,
            visible_if=[*visible_if, in_nepal],
        ),
        _field(f"{prefix}_street", "Tole / street / house no.", **shown),
    ]


def _citizenship():
    shown = {"group": "Citizenship", "visible_if": [IS_NEPALI]}
    return [
        _field("citizenship_number", "Citizenship number", max_length=60, **shown),
        _field("citizenship_issue_place", "Issued district", "search", source="districts", **shown),
        _field("citizenship_issue_date_bs", "Issued date (BS)", "bs_date", linked="citizenship_issue_date", max_length=10, **shown),
        _field("citizenship_issue_date", "Issued date (AD)", "date", linked="citizenship_issue_date_bs", **shown),
    ]


def _passport():
    shown = {"group": "Passport", "required_if": IS_FOREIGN, "collapsed_if": IS_NEPALI}
    return [
        _field("passport_number", "Passport number", max_length=60, **shown),
        _field("passport_country", "Passport country", "search", source="countries", **shown),
        _field("passport_valid_until", "Expiry date", "date", **shown),
        _field("passport_issue_date", "Issue date", "date", group="Passport"),
        _field("passport_issue_place", "Place of issue", group="Passport"),
    ]


def _driving_license():
    group = "Driving license"
    return [
        _field("driving_license_number", "License number", group=group, max_length=60),
        _field("driving_license_issue_place", "Place of issue", group=group),
        _field("driving_license_issue_date", "Issue date", "date", group=group),
        _field("driving_license_valid_until", "Valid up to", "date", group=group),
    ]


def _section(id, title, icon, area, fields=(), *, entries="", item="", min_entries=0, note="", sensitive=False):
    return {
        "id": id,
        "title": title,
        "icon": icon,
        "area": area,
        "note": note,
        "sensitive": sensitive,
        # Name of the list this section edits, or "" for a section of single fields.
        "entries": entries,
        # One entry's name, and how many must exist before the profile can be submitted.
        "item": item or title,
        "min_entries": min_entries,
        "fields": list(fields),
    }


SECTIONS = (
    _section(
        "personal", "Personal information", "user", "personal",
        [
            *_person("", "Employee's name", required=True),
            _field("date_of_birth_bs", "Date of birth (BS)", "bs_date", group="About you", linked="date_of_birth", max_length=10),
            _field("date_of_birth", "Date of birth (AD)", "date", group="About you", required=True, linked="date_of_birth_bs"),
            _field("gender", "Gender", "select", group="About you", required=True, choices=GENDERS),
            _field("marital_status", "Marital status", "select", group="About you", choices=MARITAL_STATUSES),
            _field("blood_group", "Blood group", "select", group="About you", choices=BLOOD_GROUPS),
            _field("nationality", "Nationality", "search", group="About you", required=True, source="nationalities", default=NEPALI),
            _field("religion", "Religion", "search", group="About you", choices=RELIGIONS),
            _field("ethnicity", "Ethnicity / caste group", "search", group="About you", choices=ETHNICITIES),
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
        [
            *_address("permanent", "Permanent address"),
            _field("temporary_same", "Same as permanent address", "checkbox", group="Temporary / current address"),
            *_address(
                "temporary", "Temporary / current address",
                visible_if=[{"field": "temporary_same", "in": [""]}],
            ),
        ],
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
        "emergency", "Emergency contacts", "alert", "personal",
        [
            _field("name", "Full name", required=True),
            _field("relation", "Relationship", "select", required=True, choices=RELATIONSHIPS),
            _field("phone", "Primary phone number", "phone", required=True, max_length=30),
            _field("alternate_phone", "Alternate phone number", "phone", max_length=30),
            _field("address", "Address", max_length=300),
        ],
        entries="emergency_contacts",
        item="Emergency contact",
        min_entries=MIN_EMERGENCY_CONTACTS,
        note="Add at least two people HR can call in an emergency.",
    ),
    _section(
        "identification", "Identification documents", "shield", "personal",
        [
            _field(
                "national_id_number", "National Identity Card (NID) number", "national_id",
                group="National Identity Card (Rastriya Parichaya Patra)", required=True, max_length=30,
                visible_if=[IS_NEPALI],
            ),
            *_citizenship(),
            *_passport(),
            *_driving_license(),
        ],
        note="Nepali nationals need a National Identity Card number. Other nationals need their passport details.",
        sensitive=True,
    ),
    _section(
        "education", "Education", "award", "personal",
        [
            _field("level", "Academic qualification / level", "select", required=True, choices=EDUCATION_LEVELS),
            _field("degree_name", "Degree / program name", "suggest", required=True, choices=DEGREES),
            _field("faculty", "Faculty / major", "select", required=True, choices=FACULTIES),
            _field("specialization", "Specialization"),
            _field("institution", "Institution / college name", required=True),
            _field("university", "University / board", "suggest", required=True, choices=UNIVERSITIES),
            _field("country", "Country", "search", required=True, source="countries", default=NEPAL),
            _field("status", "Status", "select", required=True, choices=EDUCATION_STATUSES),
            _field("passed_year", "Passed year", "bs_year", required=True, visible_if=[NOT_ONGOING]),
            _field("grade", "Grade / percentage / CGPA", max_length=70, visible_if=[NOT_ONGOING]),
        ],
        entries="education",
        item="Education",
        min_entries=1,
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
# The date typed by the person, and the same date in the other calendar.
LINKED_DATES = (("date_of_birth_bs", "date_of_birth"), ("citizenship_issue_date_bs", "citizenship_issue_date"))
ADDRESS_PARTS = ("country", "province", "district", "municipality", "ward_no", "street")
# (earlier, later, message for the later field)
DATE_ORDER = tuple(
    (f"{prefix}_issue_date", f"{prefix}_valid_until", "The expiry date must be after the issue date.")
    for prefix in ("passport", "driving_license")
)


def _holds(condition: dict, values: dict) -> bool:
    actual = values.get(condition["field"]) or ""
    if "in" in condition:
        return actual in condition["in"]
    return actual not in condition["not_in"]


def is_visible(field: dict, values: dict) -> bool:
    return all(_holds(condition, values) for condition in field["visible_if"])


def is_required(field: dict, values: dict) -> bool:
    needed = field["required"] or (field["required_if"] and _holds(field["required_if"], values))
    return bool(needed) and is_visible(field, values)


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
    elif kind in ("select", "search") and value not in (SOURCES.get(field["source"]) or field["choices"]):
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
    elif kind == "checkbox" and value != YES:
        raise ValidationError("Choose one of the listed options.")
    elif kind == "bs_year" and not (
        re.fullmatch(r"2[0-9]{3}", value, re.ASCII) and int(value) <= current_bs_year()
    ):
        raise ValidationError("Choose the passed year (BS) from the list.")
    elif kind == "bs_date":
        if not bs_to_ad(value):
            raise ValidationError("Enter a Nepali (BS) date that exists, as YYYY-MM-DD.")
        return ad_to_bs(bs_to_ad(value))
    elif kind in PATTERNS:
        pattern, message = PATTERNS[kind]
        if not re.fullmatch(pattern, value, re.ASCII):
            raise ValidationError(message)
    return value


def _is_usable(field: dict, value) -> bool:
    """Whether a stored value is present and still allowed; old answers may not be."""
    try:
        return bool(_clean_value(field, value))
    except ValidationError:
        return False


def _clean_entries(section: dict, entries, saved: list[dict]) -> tuple[list[dict], list[str]]:
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return [], ["Enter a list of entries."]
    if len(entries) > MAX_ENTRIES:
        return [], [f"Add at most {MAX_ENTRIES} entries."]
    cleaned, errors = [], []
    for position, entry in enumerate(entries, start=1):
        row = {}
        for field in section["fields"]:
            name, value = field["name"], entry.get(field["name"])
            if value and any(value == old.get(name) for old in saved):
                row[name] = value  # Kept until changed, even if no longer on the list.
                continue
            try:
                row[name] = _clean_value(field, value)
            except ValidationError as error:
                errors.append(f"Entry {position}, {field['label']}: {error.messages[0]}")
        start, end = row.get("from_date"), row.get("to_date")
        if start and end:
            if start > end:
                errors.append(f"Entry {position}, To: The end date cannot be before the start date.")
            elif "total_days" in row and not row["total_days"]:
                row["total_days"] = str((date.fromisoformat(end) - date.fromisoformat(start)).days + 1)
        # Hidden answers, such as the passed year of an unfinished degree, are not kept.
        for field in section["fields"]:
            if not is_visible(field, row):
                row[field["name"]] = ""
        # A row holding nothing but defaults was never filled in.
        if any(row.get(field["name"]) not in ("", field["default"]) for field in section["fields"]):
            cleaned.append(row)
    return cleaned, errors


def _place_error(values: dict, prefix: str) -> tuple[str, str] | None:
    """Return the first part of a Nepal address that does not belong with the ones above it."""
    country, province, district, municipality = (
        values[f"{prefix}_{part}"] for part in ("country", "province", "district", "municipality")
    )
    if country not in ("", NEPAL):
        return None
    districts = PLACES.get(province, {})
    if province and not districts:
        return f"{prefix}_province", "Choose one of the seven provinces."
    if district and district not in districts:
        return f"{prefix}_district", "Choose a district in the selected province."
    if municipality and municipality not in districts.get(district, ()):
        return f"{prefix}_municipality", "Choose a municipality in the selected district."
    return None


def _link_dates(values: dict, errors: dict, current: dict) -> None:
    """Keep each BS and AD pair equal, filling in the side that was not entered."""
    for bs_name, ad_name in LINKED_DATES:
        if bs_name in errors or ad_name in errors:
            continue
        bs, ad = values.get(bs_name, current[bs_name]), values.get(ad_name, current[ad_name])
        bs_changed, ad_changed = bs != current[bs_name], ad != current[ad_name]
        if bs_changed and bs and ad_changed and ad and bs_to_ad(bs) != ad:
            errors[ad_name] = ["This is not the same day as the Nepali (BS) date."]
        elif bs_changed and (bs or not ad_changed):
            values[bs_name], values[ad_name] = bs, bs_to_ad(bs)
        elif ad_changed:
            values[bs_name], values[ad_name] = ad_to_bs(ad), ad
        elif ad and not bs and ad_name in values:
            values[bs_name] = ad_to_bs(ad)


def clean_values(submitted: dict, current: dict) -> dict:
    """Validate the submitted fields only, so a partly completed draft can be saved.

    Unknown names, including HR-controlled ones, are ignored.
    """
    values, errors = {}, {}
    for name in ALL_NAMES:
        if name not in submitted:
            continue
        if name in ENTRY_SECTIONS:
            values[name], messages = _clean_entries(
                ENTRY_SECTIONS[name], submitted[name], current[name]
            )
            if messages:
                errors[name] = messages
            continue
        if submitted[name] and submitted[name] == current[name]:
            values[name] = current[name]  # Kept until changed, even if no longer on the list.
            continue
        try:
            values[name] = _clean_value(FIELDS[name], submitted[name])
        except ValidationError as error:
            errors[name] = error.messages

    if values.get("first_name") == "" and "first_name" not in errors:
        errors["first_name"] = ["Enter your first name."]
    _link_dates(values, errors, current)
    if values.get("date_of_birth", "") >= timezone.localdate().isoformat():
        errors["date_of_birth"] = ["The date of birth must be in the past."]
    merged = {**current, **values}
    for earlier, later, message in DATE_ORDER:
        if later not in errors and merged[earlier] and merged[later] and merged[later] <= merged[earlier]:
            errors[later] = [message]
    if merged["temporary_same"] == YES:
        copied = {f"temporary_{part}": merged[f"permanent_{part}"] for part in ADDRESS_PARTS}
        values.update(copied)
        merged.update(copied)
        for name in copied:
            errors.pop(name, None)
    for prefix in ("permanent", "temporary"):
        names = [f"{prefix}_{part}" for part in ADDRESS_PARTS]
        problem = _place_error(merged, prefix)
        if problem and any(merged[name] != current[name] for name in names):
            errors.setdefault(problem[0], [problem[1]])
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

    misplaced = {
        problem[0] for prefix in ("permanent", "temporary") if (problem := _place_error(values, prefix))
    }
    for section in SECTIONS:
        if section["entries"]:
            rows = values[section["entries"]]
            for position in range(1, section["min_entries"] + 1):
                check(len(rows) >= position, section, f"{section['item']} {position}")
            for position, row in enumerate(rows, start=1):
                for field in section["fields"]:
                    if is_required(field, row):
                        label = f"{section['item']} {position}: {field['label']}"
                        check(_is_usable(field, row.get(field["name"])), section, label)
            continue
        for field in section["fields"]:
            if is_required(field, values):
                name = field["name"]
                label = f"{field['group']}: {field['label']}" if field["group"] else field["label"]
                check(_is_usable(field, values[name]) and name not in misplaced, section, label, name)

    done = required - len(missing)
    return {
        "percent": done * 100 // required,
        "completed": done,
        "required": required,
        "missing": missing,
    }
