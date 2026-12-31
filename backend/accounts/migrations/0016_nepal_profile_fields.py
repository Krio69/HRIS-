"""Move saved profile answers into the Nepal address, contact and education fields.

Answers are matched to the new lists where the meaning is clear. Anything else is kept
exactly as typed, and the form asks the employee to choose again.
"""
import json
import re
from pathlib import Path

from django.db import migrations

PLACES = json.loads(
    (Path(__file__).parent.parent / "data" / "nepal_places.json").read_text(encoding="utf-8")
)
RELIGIONS = {"hindu": "Hinduism", "buddhist": "Buddhism", "muslim": "Islam", "christian": "Christianity",
             "kirati": "Kirat", "jain": "Jainism", "sikh": "Sikhism"}
RELIGION_NAMES = ("Hinduism", "Buddhism", "Islam", "Kirat", "Christianity", "Prakriti", "Bon", "Jainism", "Sikhism", "Other")
ETHNICITIES = {"brahmin": "Brahmin / Hill Brahmin", "bahun": "Brahmin / Hill Brahmin", "chettri": "Chhetri",
               "chhettri": "Chhetri", "newari": "Newar", "newa": "Newar", "sanyasi": "Sanyasi / Dashnami",
               "dashnami": "Sanyasi / Dashnami"}
ETHNICITY_NAMES = ("Brahmin / Hill Brahmin", "Chhetri", "Newar", "Tamang", "Magar", "Tharu", "Rai", "Limbu", "Gurung",
                   "Sherpa", "Madhesi", "Dalit", "Muslim", "Thakuri", "Sanyasi / Dashnami", "Other")
RELATIONS = {"dad": "Father", "mom": "Mother", "mum": "Mother", "wife": "Spouse", "husband": "Spouse"}
RELATION_NAMES = ("Father", "Mother", "Spouse", "Son", "Daughter", "Brother", "Sister", "Uncle", "Aunt",
                  "Guardian", "Friend", "Other")
LEVELS = {"masters": "Master's", "bachelors": "Bachelor's", "high school": "High School / +2",
          "secondary school": "Other"}
LEVEL_NAMES = ("High School / +2", "Diploma", "Bachelor's", "Master's", "MPhil", "PhD", "Other")
FACULTIES = {"science": "Science & Technology", "humanities": "Humanities & Social Sciences",
             "agriculture": "Agriculture & Forestry", "medicine": "Medicine & Health Sciences"}
FACULTY_NAMES = ("Science & Technology", "Management", "Humanities & Social Sciences", "Engineering", "Education",
                 "Law", "Medicine & Health Sciences", "Agriculture & Forestry", "Other")
OLD_DISTRICTS = {"kavre": "Kavrepalanchok", "tanahu": "Tanahun", "makawanpur": "Makwanpur", "dhanusa": "Dhanusha",
                 "sindhupalchowk": "Sindhupalchok", "kapilbastu": "Kapilvastu", "chitawan": "Chitwan",
                 "tehrathum": "Terhathum"}
TYPE_WORDS = re.compile(r"\b(sub-?metropolitan|metropolitan|rural|municipality|city|gaupalika|nagarpalika|vdc)\b")


def match(value, names, aliases=()):
    """Return the listed name for a typed answer, or the answer unchanged."""
    key = value.strip().casefold()
    for name in names:
        if name.casefold() == key:
            return name
    return dict(aliases).get(key, value)


def plain(name):
    return " ".join(TYPE_WORDS.sub(" ", name.casefold()).split())


def convert_address(data, prefix):
    get = lambda part: data.get(f"{prefix}_{part}", "")  # noqa: E731
    house, street = data.pop(f"{prefix}_house_no", ""), get("street")
    if house:
        data[f"{prefix}_street"] = f"{street}, House no. {house}" if street else f"House no. {house}"
    country = get("country")
    if country.strip().casefold() == "nepal":
        data[f"{prefix}_country"] = country = "Nepal"
    if country not in ("", "Nepal"):
        return
    ward = get("ward_no").strip()
    if ward.isascii() and ward.isdigit() and 1 <= int(ward) <= 35:
        data[f"{prefix}_ward_no"] = str(int(ward))

    district = match(get("district").removesuffix(" District"), [d for ds in PLACES.values() for d in ds], OLD_DISTRICTS)
    province = next((name for name, districts in PLACES.items() if district in districts), None)
    if province is None:
        typed = re.sub(r"\b(province|no|pradesh)\b\.?", "", get("province").casefold()).strip(" .")
        for number, name in enumerate(PLACES, start=1):
            if typed in (str(number), name.removesuffix(" Province").casefold()):
                data[f"{prefix}_province"] = name
        return
    # A recognised district always decides the province.
    data[f"{prefix}_district"], data[f"{prefix}_province"] = district, province
    municipality = get("municipality")
    if municipality:
        listed = PLACES[province][district]
        same = [name for name in listed if name.casefold() == municipality.strip().casefold()]
        same = same or [name for name in listed if plain(name) == plain(municipality)]
        if len(same) == 1:
            data[f"{prefix}_municipality"] = same[0]


def convert_education(row):
    row = dict(row)
    row["level"] = match(row.get("level", ""), LEVEL_NAMES, LEVELS)
    faculty = match(row.get("faculty", ""), FACULTY_NAMES, FACULTIES)
    if faculty and faculty not in FACULTY_NAMES:
        # The typed faculty stays readable while the employee picks one from the list.
        row["specialization"] = ", ".join(filter(None, [faculty, row.get("specialization", "")]))
        faculty = ""
    row["faculty"] = faculty
    division = row.pop("division", "")
    if division:
        row["grade"] = ", ".join(filter(None, [row.get("grade", ""), division]))
    if row.get("country", "").strip().casefold() == "nepal":
        row["country"] = "Nepal"
    year = row.get("passed_year", "")
    if year:
        row.setdefault("status", "Completed")
        # AD years on this form end in 2033, before the first BS year still in use (2034 = 1977).
        if int(year) <= 2033:
            row["passed_year"] = str(int(year) + 57)
    return row


def convert_personal(data):
    data = dict(data)
    if data.get("religion"):
        data["religion"] = match(data["religion"], RELIGION_NAMES, RELIGIONS)
    if data.get("ethnicity"):
        data["ethnicity"] = match(data["ethnicity"], ETHNICITY_NAMES, ETHNICITIES)
    contact = {
        "name": data.pop("emergency_name", ""),
        "relation": match(data.pop("emergency_relation", ""), RELATION_NAMES, RELATIONS),
        "phone": data.pop("emergency_mobile", ""),
        "alternate_phone": data.pop("emergency_telephone", ""),
        "address": "",
    }
    if any(contact.values()):
        data["emergency_contacts"] = [contact, *data.get("emergency_contacts", [])]
    if data.get("education"):
        data["education"] = [convert_education(row) for row in data["education"]]
    for prefix in ("temporary", "permanent"):
        convert_address(data, prefix)
    return data


def convert_sensitive(data):
    data = dict(data)
    if data.get("citizenship_issue_place"):
        data["citizenship_issue_place"] = match(
            data["citizenship_issue_place"].removesuffix(" District"),
            [district for districts in PLACES.values() for district in districts],
            OLD_DISTRICTS,
        )
    return data


def convert_saved_profiles(apps, schema_editor):
    database = schema_editor.connection.alias
    for model, convert in (("PersonalDetails", convert_personal), ("EmployeeOverview", convert_sensitive)):
        records = apps.get_model("accounts", model).objects.using(database)
        for record in records.all():
            converted = convert(record.data)
            if converted != record.data:
                # update() leaves updated_at alone: the employee did not change anything.
                records.filter(pk=record.pk).update(data=converted)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0015_profile_permissions_and_drafts"),
    ]

    operations = [
        migrations.RunPython(convert_saved_profiles, migrations.RunPython.noop),
    ]
