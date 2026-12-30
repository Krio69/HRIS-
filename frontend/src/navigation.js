const personalPages = [
  "my-details", "presence", "my-month", "my-week", "daily-work", "leave",
  "my-attendance", "company-calendar", "my-performance",
];

const managementPages = [
  "online-users", "users", "employee-profiles", "daily-attendance", "attendance", "leave", "daily-work",
  "team-work", "evaluations", "company-calendar", "assignments", "roles",
  "evaluation-settings", "audit-log",
];

/** Order the menu by priority and drop repeats, such as own and team Leave. */
export function sortNavigation(items, isAdmin) {
  const order = isAdmin
    ? ["dashboard", ...managementPages, ...personalPages]
    : ["dashboard", ...personalPages, ...managementPages];
  const rank = (item) => {
    const position = order.indexOf(item.id);
    return position === -1 ? order.length : position;
  };
  return items
    .filter((item, index) => items.findIndex((other) => other.id === item.id) === index)
    .sort((first, second) => rank(first) - rank(second));
}

export const pageIcons = {
  dashboard: "dashboard",
  "my-details": "user",
  presence: "clock",
  "my-month": "target",
  "my-week": "list",
  "daily-work": "briefcase",
  leave: "sun",
  "my-attendance": "calendar-check",
  "company-calendar": "calendar",
  "my-performance": "award",
  "online-users": "activity",
  users: "users",
  "employee-profiles": "file",
  "daily-attendance": "calendar-check",
  attendance: "chart",
  "team-work": "users",
  evaluations: "award",
  assignments: "link",
  roles: "shield",
  "evaluation-settings": "sliders",
  "audit-log": "file",
};
