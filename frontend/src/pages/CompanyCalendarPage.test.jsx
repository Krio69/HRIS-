import { afterEach, describe, expect, it } from "vitest";
import { button, change, cleanup, click, render, stubApi } from "../testUtils.jsx";
import CompanyCalendarPage from "./CompanyCalendarPage.jsx";

const months = [
  { id: 13, bs_year: 2083, month_number: 1, name: "Baisakh", ad_start: "2026-04-14", ad_end: "2026-05-14" },
  { id: 14, bs_year: 2083, month_number: 2, name: "Jestha", ad_start: "2026-05-15", ad_end: "2026-06-14" },
];
const holiday = { id: 5, ad_date: "2026-05-01", name: "Stored holiday", notes: "Office closed" };

function calendar(month, canManage = false) {
  const days = [];
  const date = new Date(`${month.ad_start}T00:00:00Z`);
  for (let bsDay = 1; date.toISOString().slice(0, 10) <= month.ad_end; bsDay += 1) {
    const adDate = date.toISOString().slice(0, 10);
    const weekday = date.getUTCDay();
    const dayHoliday = adDate === holiday.ad_date ? holiday : null;
    const regularType = weekday === 6 ? "weekend" : "working";
    days.push({
      ad_date: adDate,
      bs_day: bsDay,
      weekday,
      is_weekend: weekday === 6,
      day_type: dayHoliday ? "holiday" : regularType,
      holiday: dayHoliday,
      tithi: dayHoliday ? "Purnima" : "Dashami",
    });
    date.setUTCDate(date.getUTCDate() + 1);
  }
  return {
    today: "2026-04-20",
    month,
    months,
    days,
    upcoming_holidays: [{ ...days[0], ad_date: holiday.ad_date, bs_day: 18, bs_month: "Baisakh", bs_year: 2083, holiday }],
    can_manage: canManage,
  };
}

describe("CompanyCalendarPage", () => {
  afterEach(cleanup);

  it("places stored days under the right weekday and marks each day type", async () => {
    stubApi(() => calendar(months[0]));
    const view = await render(<CompanyCalendarPage />);
    expect(view.textContent).toContain("Baisakh 2083 BS");

    const firstWeek = view.querySelector("tbody tr").children;
    expect(firstWeek[1].textContent).toBe("");
    expect(firstWeek[2].textContent).toContain("14 Apr"); // A Tuesday
    expect(firstWeek[6].className).toContain("calendar-weekend");
    const holidayCell = view.querySelector("td.calendar-holiday");
    expect(holidayCell.textContent).toContain("Stored holiday");
    expect(holidayCell.textContent).toContain("18");
    expect(holidayCell.querySelector(".calendar-tithi-key").textContent).toBe("Purnima");
    expect(firstWeek[2].querySelector(".calendar-tithi").textContent).toBe("Dashami");
    expect(view.querySelector('td[aria-current="date"]').textContent).toContain("20 Apr");
    expect(view.querySelector('[aria-label="Calendar legend"]').children).toHaveLength(4);
    expect(view.textContent).toContain("Office closed");
    expect(button(view, "Add holiday")).toBeUndefined();
    expect(button(view, "Edit")).toBeUndefined();
  });

  it("moves between months and stops at the ends of the calendar", async () => {
    stubApi((path) => calendar(path.endsWith("/14/") ? months[1] : months[0]));
    const view = await render(<CompanyCalendarPage />);
    expect(button(view, "Previous month").disabled).toBe(true);
    await click(button(view, "Next month"));
    expect(view.textContent).toContain("Jestha 2083 BS");
    expect(view.textContent).toContain("No company holidays this month.");
    expect(button(view, "Next month").disabled).toBe(true);
    await click(button(view, "Today"));
    expect(view.textContent).toContain("Baisakh 2083 BS");
  });

  it("lets HR rename a stored holiday", async () => {
    const mock = stubApi((path, options) => (
      options.method === "PATCH" ? holiday : calendar(months[0], true)
    ));
    const view = await render(<CompanyCalendarPage />);
    await click(button(view, "Edit"));
    await change(view.querySelector('form input[maxlength="120"]'), "New name");
    await click(button(view, "Save holiday"));
    const [path, options] = mock.mock.calls.find(([, request]) => request.method === "PATCH");
    expect(path).toBe("/api/calendar/holidays/5/");
    expect(JSON.parse(options.body)).toEqual({ ad_date: "2026-05-01", name: "New name", notes: "Office closed" });
    expect(view.querySelector("form")).toBeNull();
  });

  it("explains when no calendar is stored", async () => {
    stubApi(() => ({ ...calendar(months[0]), month: null, months: [], days: [] }));
    const view = await render(<CompanyCalendarPage />);
    expect(view.textContent).toContain("No calendar has been set up yet.");
  });
});
