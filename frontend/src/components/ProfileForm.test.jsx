import { readFileSync } from "node:fs";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { adToBs, bsToAd } from "../profileFields.js";
import { profileResponse, startsWith } from "../testProfile.js";
import { button, change, cleanup, click, render, settle, stubApi } from "../testUtils.jsx";
import ProfileForm from "./ProfileForm.jsx";

const data = (name) => JSON.parse(readFileSync(`../backend/accounts/data/${name}.json`, "utf8"));
const months = data("bs_month_lengths");
const options = {
  countries: ["Nepal", "India", "Indonesia"], nationalities: ["Nepali", "Indian"], districts: ["Jhapa"],
  places: data("nepal_places"), bs_months: months, bs_year: 2083,
};

const field = (name, label, type = "text", extra = {}) => ({
  name, label, type, group: "", required: false, max_length: 150, choices: [], source: "", default: "",
  visible_if: [], required_if: null, linked: "", collapsed_if: null, ...extra,
});
const section = (id, fields, extra = {}) => ({
  id, title: id, icon: "user", area: "personal", note: "", sensitive: false, entries: "", item: id, min_entries: 0, fields, ...extra,
});
const inNepal = (prefix) => ({ field: `${prefix}_country`, in: ["", "Nepal"] });
const address = (prefix, group, visible = []) => [
  field(`${prefix}_country`, "Country", "search", { group, source: "countries", default: "Nepal", required: true, visible_if: visible }),
  field(`${prefix}_province`, "Province", "province", { group, required: true, visible_if: visible }),
  field(`${prefix}_district`, "District", "district", { group, required_if: inNepal(prefix), visible_if: visible }),
  field(`${prefix}_municipality`, "Municipality", "municipality", { group, required: true, visible_if: visible }),
  field(`${prefix}_ward_no`, "Ward no.", "select", { group, required: true, choices: ["1", "2"], visible_if: [...visible, inNepal(prefix)] }),
];
const nepali = { field: "nationality", in: ["", "Nepali"] };
const foreign = { field: "nationality", not_in: ["", "Nepali"] };
const finished = [{ field: "status", not_in: ["Ongoing / Pursuing"] }];
const profile = {
  ...profileResponse,
  sections: [
    section("personal", [
      field("date_of_birth_bs", "BS", "bs_date", { linked: "date_of_birth" }),
      field("date_of_birth", "AD", "date", { linked: "date_of_birth_bs" }),
      field("religion", "Religion", "search", { choices: ["Hinduism", "Buddhism"] }),
      field("nationality", "Nationality", "search", { source: "nationalities", default: "Nepali" }),
    ]),
    section("address", [
      ...address("permanent", "Permanent"),
      field("temporary_same", "Same as permanent address", "checkbox", { group: "Temporary" }),
      ...address("temporary", "Temporary", [{ field: "temporary_same", in: [""] }]),
    ]),
    section("identity", [
      field("national_id_number", "NID", "national_id", { group: "NID", required: true, visible_if: [nepali] }),
      field("passport_number", "Passport number", "text", { group: "Passport", required_if: foreign, collapsed_if: nepali }),
    ]),
    section("contacts", [field("name", "Full name", "text", { required: true })], { entries: "emergency_contacts", item: "Emergency contact", min_entries: 2 }),
    section("education", [
      field("degree_name", "Degree", "suggest", { choices: ["BBA", "BBS"] }),
      field("country", "Country", "search", { source: "countries", default: "Nepal" }),
      field("status", "Status", "select", { choices: ["Completed", "Ongoing / Pursuing"] }),
      field("passed_year", "Passed year", "bs_year", { required: true, visible_if: finished }),
      field("grade", "Grade", "text", { visible_if: finished }),
    ], { entries: "education", item: "Education", min_entries: 1 }),
  ],
  values: {},
};

const $ = (view, id) => view.querySelector(`#${id}`);
const shownOptions = (view) => [...view.querySelectorAll("[role=option]")].map((item) => item.textContent);

async function choose(view, id, text) {
  await click($(view, id));
  await change($(view, id), text);
  await act(async () => $(view, id).dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })));
}

let mock;
async function open(sectionId, values = {}) {
  const shown = { ...profile, values: { emergency_contacts: [], education: [], ...values } };
  mock = stubApi((path) => (path.endsWith("/options/") ? options : shown));
  return render(<ProfileForm profile={shown} startSection={sectionId} onSaved={() => {}} onClose={() => {}} />);
}
async function saved(view) {
  await click(button(view, "Save Draft"));
  return JSON.parse(mock.mock.calls.at(-1)[1].body);
}

describe("date conversion", () => {
  it.each([
    ["2000-01-01", "1943-04-14"], ["2057-09-18", "2001-01-02"], ["2062-01-30", "2005-05-13"],
    ["2062-02-01", "2005-05-14"], ["2062-02-32", "2005-06-14"], ["2083-09-16", "2026-12-31"],
  ])("converts %s BS to %s AD and back", (bs, ad) => {
    expect(bsToAd(bs, months)).toBe(ad);
    expect(adToBs(ad, months)).toBe(bs);
  });

  it("returns nothing for days that do not exist", () => {
    for (const wrong of ["2062-01-31", "1999-01-01", "2062-13-01", ""]) expect(bsToAd(wrong, months)).toBe("");
    for (const wrong of ["1900-01-01", "2100-01-01", ""]) expect(adToBs(wrong, months)).toBe("");
  });
});

describe("ProfileForm", () => {
  beforeEach(() => { vi.spyOn(console, "error"); });
  afterEach(async () => {
    expect(console.error).not.toHaveBeenCalled();
    await cleanup();
    vi.restoreAllMocks();
  });

  it("fills in the AD date from the Nepali one, and the other way round", async () => {
    const view = await open("personal");
    const [year, month, day] = view.querySelectorAll("select");
    await change(year, "2062");
    await change(month, "01");
    expect(day.options).toHaveLength(31); // 30 days and the prompt
    expect($(view, "profile-date_of_birth").value).toBe("");
    await change(day, "30");
    expect($(view, "profile-date_of_birth").value).toBe("2005-05-13");
    await change($(view, "profile-date_of_birth"), "2001-01-02");
    expect([year.value, month.value, day.value]).toEqual(["2057", "09", "18"]);
    expect(await saved(view)).toMatchObject({ date_of_birth: "2001-01-02", date_of_birth_bs: "2057-09-18", nationality: "Nepali" });
  });

  it("filters a searchable list and refuses other text", async () => {
    const view = await open("personal");
    await click($(view, "profile-religion"));
    expect(shownOptions(view)).toEqual(["Hinduism", "Buddhism"]);
    await change($(view, "profile-religion"), "bud");
    expect(shownOptions(view)).toEqual(["Buddhism"]);
    await click(view.querySelector("[role=option]"));
    expect($(view, "profile-religion").value).toBe("Buddhism");
    await choose(view, "profile-religion", "Jedi");
    expect($(view, "profile-religion").value).toBe("Buddhism");
  });

  it("asks for a new choice when a saved answer is no longer listed", async () => {
    const view = await open("personal", { religion: "Hindu" });
    expect($(view, "profile-religion").value).toBe("Hindu");
    expect($(view, "profile-religion-error").textContent).toContain("choose again");
    await choose(view, "profile-religion", "hin");
    expect($(view, "profile-religion-error")).toBeNull();
  });

  it("narrows Nepal addresses and clears the parts that no longer fit", async () => {
    const view = await open("address");
    expect($(view, "profile-permanent_country").value).toBe("Nepal");
    expect($(view, "profile-permanent_district").disabled).toBe(true);
    await change($(view, "profile-permanent_province"), "Koshi Province");
    await click($(view, "profile-permanent_district"));
    expect(shownOptions(view)).toHaveLength(14);
    await choose(view, "profile-permanent_district", "jhapa");
    await choose(view, "profile-permanent_municipality", "damak");
    await change($(view, "profile-permanent_ward_no"), "2");

    await click($(view, "profile-temporary_same"));
    expect($(view, "profile-temporary_district")).toBeNull();
    expect(await saved(view)).toMatchObject({
      permanent_municipality: "Damak Municipality", temporary_same: "Yes", temporary_municipality: "Damak Municipality", temporary_ward_no: "2",
    });

  });

  it("uses free text outside Nepal", async () => {
    const view = await open("address", { permanent_country: "Nepal", permanent_province: "Koshi Province", permanent_district: "Jhapa", permanent_municipality: "Damak Municipality", permanent_ward_no: "1" });
    await choose(view, "profile-permanent_country", "india");
    expect($(view, "profile-permanent_ward_no")).toBeNull();
    expect($(view, "profile-permanent_municipality").value).toBe("");
    expect(view.textContent).toContain("State / province *");
    expect(view.textContent).toContain("District / county");
    await change($(view, "profile-permanent_province"), "Bihar");
    expect(await saved(view)).toMatchObject({ permanent_country: "India", permanent_province: "Bihar", permanent_district: "" });
  });

  it("asks Nepalis for their NID and other nationals for a passport", async () => {
    let view = await open("identity");
    expect($(view, "profile-national_id_number")).not.toBeNull();
    expect(view.querySelector("details").open).toBe(false);
    await cleanup();
    view = await open("identity", { nationality: "Indian" });
    expect($(view, "profile-national_id_number")).toBeNull();
    expect(view.querySelector("details")).toBeNull();
    expect(view.textContent).toContain("Passport number *");
  });

  it("always offers two emergency contacts", async () => {
    const view = await open("contacts");
    expect(view.querySelectorAll("fieldset")).toHaveLength(2);
    expect(startsWith(view, "Remove")).toBeUndefined();
    await click(button(view, "+ Add another emergency contact"));
    expect(view.querySelectorAll("fieldset")).toHaveLength(3);
    await change($(view, "contacts-2-name"), "Sita");
    await click(view.querySelector("[aria-label='Remove entry 1']"));
    expect((await saved(view)).emergency_contacts).toEqual([{}, { name: "Sita" }]);
  });

  it("hides the year and grade of an unfinished degree and accepts an unlisted one", async () => {
    const view = await open("education");
    const years = [...$(view, "education-0-passed_year").options].map((item) => item.textContent);
    expect([years[1], years.at(-1)]).toEqual(["2083 BS / 2026 AD", "2040 BS / 1983 AD"]);
    await choose(view, "education-0-degree_name", "BHM");
    await change($(view, "education-0-status"), "Ongoing / Pursuing");
    expect($(view, "education-0-passed_year")).toBeNull();
    expect($(view, "education-0-grade")).toBeNull();
    expect((await saved(view)).education).toEqual([{ country: "Nepal", degree_name: "BHM", status: "Ongoing / Pursuing" }]);
  });

  it("offers to load the lists again when that fails", async () => {
    let working = false;
    stubApi(() => (working ? options : { httpStatus: 500, body: {} }));
    const view = await render(<ProfileForm profile={{ ...profile, values: {} }} startSection="personal" onSaved={() => {}} onClose={() => {}} />);
    expect(view.querySelector("[role=alert]").textContent).toContain("lists could not be loaded");
    working = true;
    await click(button(view, "Try again"));
    await settle();
    expect(view.querySelector("[role=alert]")).toBeNull();
  });
});
