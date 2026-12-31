import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { api, getCsrfToken } from "./api.js";
import { pageIcons, sortNavigation } from "./navigation.js";
import ChangePasswordPage from "./pages/ChangePasswordPage.jsx";
import EmailVerificationPage from "./pages/EmailVerificationPage.jsx";
import ForgotPasswordPage from "./pages/ForgotPasswordPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import ResetPasswordPage from "./pages/ResetPasswordPage.jsx";
import RolesPage from "./pages/RolesPage.jsx";
import UsersPage from "./pages/UsersPage.jsx";
import AssignmentsPage from "./pages/AssignmentsPage.jsx";
import MyMonthPage from "./pages/MyMonthPage.jsx";
import MyWeekPage from "./pages/MyWeekPage.jsx";
import SupervisorWorkPage from "./pages/SupervisorWorkPage.jsx";
import NotificationCenter from "./pages/NotificationCenter.jsx";
import AttendancePage from "./pages/AttendancePage.jsx";
import DailyAttendancePage from "./pages/DailyAttendancePage.jsx";
import SupervisorEvaluationsPage from "./pages/SupervisorEvaluationsPage.jsx";
import MyPerformancePage from "./pages/MyPerformancePage.jsx";
import EvaluationSettingsPage from "./pages/EvaluationSettingsPage.jsx";
import AuditLogPage from "./pages/AuditLogPage.jsx";
import LeavePage from "./pages/LeavePage.jsx";
import DailyWorkPage from "./pages/DailyWorkPage.jsx";
import MyAttendancePage from "./pages/MyAttendancePage.jsx";
import PresencePage from "./pages/PresencePage.jsx";
import OnlineUsersPage from "./pages/OnlineUsersPage.jsx";
import MyDetailsPage from "./pages/MyDetailsPage.jsx";
import EmployeeProfilesPage from "./pages/EmployeeProfilesPage.jsx";
import CompanyCalendarPage from "./pages/CompanyCalendarPage.jsx";
import OnlineSummary from "./components/OnlineSummary.jsx";
import PresenceCard from "./components/PresenceCard.jsx";
import ChatWidget from "./components/ChatWidget.jsx";
import BrandLogo from "./components/BrandLogo.jsx";
import ConfirmDialog from "./components/ConfirmDialog.jsx";
import Credit from "./components/Credit.jsx";
import Icon from "./components/Icon.jsx";
import Skeleton from "./components/Skeleton.jsx";
import ToastViewport from "./components/ToastViewport.jsx";

const DashboardPage = lazy(() => import("./pages/DashboardPage.jsx"));

const adminNavigation = [
  { id: "users", label: "User accounts", permission: "users.view" },
  { id: "employee-profiles", label: "Employee Profiles", permission: "profiles.view" },
  { id: "assignments", label: "Supervisor assignments", permission: "organisation.assign_supervisor" },
  { id: "roles", label: "Roles and permissions", permission: "roles.view" },
];

// Set while someone is signed in on this tab. A refresh keeps them signed in; leaving HRIS does not.
const SIGNED_IN = "hris-signed-in";

function isRefresh() {
  return performance.getEntriesByType?.("navigation")[0]?.type === "reload"
    && sessionStorage.getItem(SIGNED_IN) === "1";
}

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [verificationMessage, setVerificationMessage] = useState("");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const profileRef = useRef(null);
  const profileTriggerRef = useRef(null);
  const pathname = window.location.pathname;

  const loadSession = useCallback(async () => {
    try {
      await getCsrfToken();
      if (!isRefresh()) {
        sessionStorage.removeItem(SIGNED_IN);
        await api("/api/auth/logout/", { method: "POST" });
        return;
      }
      const session = await api("/api/auth/me/");
      setUser(session.user);
    } catch (requestError) {
      if (requestError.message !== "Authentication required.") {
        setError(requestError.message);
      }
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (pathname !== "/") {
      setLoading(false);
      return;
    }
    loadSession();
    // Going back and forward can restore the old screen from memory, so start again from sign-in.
    function handlePageShow(event) {
      if (!event.persisted) return;
      sessionStorage.removeItem(SIGNED_IN);
      setUser(null);
      window.location.reload();
    }
    window.addEventListener("pageshow", handlePageShow);
    return () => window.removeEventListener("pageshow", handlePageShow);
  }, [loadSession, pathname]);

  useEffect(() => {
    function handlePointerDown(event) {
      if (profileRef.current && !profileRef.current.contains(event.target)) {
        setProfileOpen(false);
      }
    }
    function handleKeyDown(event) {
      if (event.key === "Escape") setMobileMenuOpen(false);
      if (event.key === "Escape" && profileOpen) {
        setProfileOpen(false);
        profileTriggerRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [profileOpen]);

  useEffect(() => {
    function expandOnMobile() {
      if (window.innerWidth < 1024) setSidebarCollapsed(false);
    }
    expandOnMobile();
    window.addEventListener("resize", expandOnMobile);
    return () => window.removeEventListener("resize", expandOnMobile);
  }, []);

  function signIn(signedInUser) {
    sessionStorage.setItem(SIGNED_IN, "1");
    setError("");
    setUser(signedInUser);
  }

  async function signOut() {
    try {
      await api("/api/auth/logout/", { method: "POST" });
      setUser(null);
      setPage(null);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function sendVerificationEmail() {
    setVerificationMessage("");
    try {
      const result = await api("/api/auth/email-verification/request/", { method: "POST" });
      setVerificationMessage(result.detail);
    } catch (requestError) {
      setVerificationMessage(requestError.message);
    }
  }

  if (pathname === "/forgot-password") return <ForgotPasswordPage />;
  if (pathname === "/reset-password") return <ResetPasswordPage />;
  if (pathname === "/verify-email") return <EmailVerificationPage />;
  if (loading) {
    return <main className="p-8"><Skeleton className="mx-auto max-w-3xl" label="Loading your workspace…" rows={6} /></main>;
  }
  if (!user) {
    return <LoginPage onLogin={signIn} initialError={error} />;
  }
  if (user.must_change_password) {
    return <ChangePasswordPage user={user} onChanged={setUser} />;
  }

  const permissions = new Set(user.permissions || []);
  const workNavigation = [];
  if (user.employee_profile_id && permissions.has("tasks.view_own")) {
    workNavigation.push(
      { id: "my-month", label: "My Month" },
      { id: "my-week", label: "My Week" },
    );
  }
  if (permissions.has("presence.record_own")) {
    workNavigation.push({ id: "presence", label: "Check-In / Check-Out" });
  }
  if (permissions.has("presence.view_all")) {
    workNavigation.push({ id: "online-users", label: "Online Users" });
  }
  workNavigation.push({ id: "company-calendar", label: "Company Calendar" });
  if (user.employee_profile_id && permissions.has("leave.view_own")) {
    workNavigation.push({ id: "leave", label: "Leave" });
  }
  if (user.employee_profile_id && permissions.has("daily_work.view_own")) {
    workNavigation.push({ id: "daily-work", label: "Daily Work" });
  }
  if (user.employee_profile_id && permissions.has("attendance.view_own")) {
    workNavigation.push({ id: "my-attendance", label: "My Attendance" });
  }
  if (user.employee_profile_id && permissions.has("evaluations.view_own")) {
    workNavigation.push({ id: "my-performance", label: "My Performance" });
  }
  if (permissions.has("tasks.view_team")) {
    workNavigation.push({ id: "team-work", label: "Team work" });
  }
  if (
    permissions.has("leave.view_team")
    || permissions.has("leave.view_all")
  ) {
    workNavigation.push({ id: "leave", label: "Leave" });
  }
  if (
    permissions.has("daily_work.view_team")
    || permissions.has("daily_work.view_all")
  ) {
    workNavigation.push({ id: "daily-work", label: "Daily Work" });
  }
  if (permissions.has("attendance.manage")) {
    workNavigation.push(
      { id: "daily-attendance", label: "Daily Attendance" },
      { id: "attendance", label: "Monthly attendance" },
    );
  } else if (permissions.has("attendance.view_team") || permissions.has("attendance.view_all")) {
    workNavigation.push({ id: "attendance", label: "Team attendance" });
  }
  if (permissions.has("evaluations.manage") || permissions.has("evaluations.unlock")) {
    workNavigation.push({ id: "evaluations", label: "Monthly evaluations" });
  }
  if (
    permissions.has("reports.view_own")
    || permissions.has("reports.view_team")
    || permissions.has("reports.view_all")
  ) {
    workNavigation.push({ id: "dashboard", label: "Dashboard" });
  }
  if (permissions.has("evaluations.manage_settings")) {
    workNavigation.push({ id: "evaluation-settings", label: "Evaluation settings" });
  }
  if (permissions.has("audit_logs.view") || permissions.has("audit_logs.view_all")) {
    workNavigation.push({ id: "audit-log", label: "Audit log" });
  }
  workNavigation.push({ id: "my-details", label: "My Details" });
  const visibleNavigation = sortNavigation([
    ...workNavigation,
    ...adminNavigation.filter((item) => permissions.has(item.permission)),
  ], permissions.has("users.view"));
  const activePage = page || visibleNavigation[0]?.id || "workspace";
  const notificationTargets = {
    "/team-work": "team-work",
    "/online-users": "online-users",
    "/leave": "leave",
    "/daily-work": "daily-work",
    "/attendance": "attendance",
    "/daily-attendance": "daily-attendance",
    "/evaluations": "evaluations",
    "/dashboard": "dashboard",
    "/my-month": "my-month",
    "/my-week": "my-week",
    "/my-details": "my-details",
    "/employee-profiles": "employee-profiles",
  };

  const today = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kathmandu", weekday: "long", day: "numeric", month: "long", year: "numeric",
  }).format(new Date());

  function openPage(id) {
    setPage(id);
    setMobileMenuOpen(false);
  }

  return (
    <div className={`app-shell ${sidebarCollapsed ? "app-shell-collapsed" : ""}`}>
      {mobileMenuOpen && (
        <button className="sidebar-overlay" type="button" aria-label="Close menu" onClick={() => setMobileMenuOpen(false)} />
      )}
      <aside className={`app-sidebar ${mobileMenuOpen ? "app-sidebar-open" : ""}`} id="app-sidebar">
        <div className="sidebar-brand">
          <BrandLogo className="h-11 w-11" />
          <div className="sidebar-text">
            <p className="text-sm font-bold uppercase tracking-[0.15em] text-brand-bright">HRIS</p>
            <h1 className="text-base font-semibold">Work management</h1>
          </div>
        </div>
        <nav aria-label="Main navigation" className="sidebar-nav">
          {visibleNavigation.map((item) => (
            <button
              key={item.id}
              type="button"
              title={sidebarCollapsed ? item.label : undefined}
              aria-current={activePage === item.id ? "page" : undefined}
              className={`nav-link ${activePage === item.id ? "nav-link-active" : ""}`}
              onClick={() => openPage(item.id)}
            >
              <Icon name={pageIcons[item.id] || "file"} />
              <span className="sidebar-text">{item.label}</span>
            </button>
          ))}
        </nav>
        <button
          className="sidebar-toggle"
          type="button"
          aria-expanded={!sidebarCollapsed}
          title={sidebarCollapsed ? "Expand navigation" : undefined}
          onClick={() => setSidebarCollapsed((current) => !current)}
        >
          <Icon name={sidebarCollapsed ? "chevron-right" : "chevron-left"} />
          <span className="sidebar-text">{sidebarCollapsed ? "Expand navigation" : "Collapse navigation"}</span>
        </button>
      </aside>

      <div className="app-main">
        <header className="app-header">
          <div className="flex min-w-0 items-center gap-3">
            <button
              className="mobile-menu-button"
              type="button"
              aria-label="Open menu"
              aria-expanded={mobileMenuOpen}
              aria-controls="app-sidebar"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Icon name="menu" />
            </button>
            <div className="min-w-0">
              <p className="truncate font-semibold">Welcome, {user.first_name || user.username}</p>
              <p className="hidden text-sm text-slate-500 sm:block">{today}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <NotificationCenter onNavigate={(target) => {
              const nextPage = notificationTargets[target];
              if (nextPage) setPage(nextPage);
            }} />
            <div className="relative" ref={profileRef}>
              <button
                ref={profileTriggerRef}
                className="profile-trigger"
                type="button"
                aria-label="Profile menu"
                aria-expanded={profileOpen}
                aria-controls="profile-menu"
                onClick={() => setProfileOpen((current) => !current)}
              >
                <span className="profile-avatar" aria-hidden="true">
                  {(user.first_name || user.username || "U").slice(0, 1).toUpperCase()}
                </span>
                <span className="hidden text-left lg:block">
                  <span className="block font-semibold">{user.first_name} {user.last_name}</span>
                  <span className="block text-xs text-slate-500">
                    {user.is_platform_superuser ? "Platform superuser" : (user.groups || []).join(", ") || user.employee_type || "Employee"}
                  </span>
                </span>
                <span className="profile-chevron"><Icon name="chevron-down" className="h-4 w-4" /></span>
              </button>
              {profileOpen && (
                <div className="profile-menu" id="profile-menu" aria-label="Profile actions">
                  <p className="truncate px-3 py-2 text-sm text-slate-600">{user.email || user.username}</p>
                  <button
                    className="profile-menu-action"
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      setPage("my-details");
                    }}
                  >
                    My details
                  </button>
                  <button
                    className="profile-menu-action"
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      signOut();
                    }}
                  >
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {user.email && !user.email_verified && (
          <section className="verify-notice" aria-live="polite">
            <p className="flex items-center gap-2 text-sm font-medium"><Icon name="alert" /> Verify your email address to enable password recovery.</p>
            <button className="button-small" type="button" onClick={sendVerificationEmail}>Send verification link</button>
            {verificationMessage && <p className="w-full text-sm">{verificationMessage}</p>}
          </section>
        )}

        <main key={activePage} className="app-content page-enter">
          {activePage === "users" && permissions.has("users.view") ? <UsersPage user={user} /> : null}
          {activePage === "employee-profiles" && permissions.has("profiles.view") ? (
            <EmployeeProfilesPage
              permissions={{
                review: permissions.has("profiles.review"),
                manageEmployment: permissions.has("profiles.manage_employment"),
                superuser: user.is_platform_superuser,
              }}
            />
          ) : null}
          {activePage === "assignments" && permissions.has("organisation.assign_supervisor") ? <AssignmentsPage /> : null}
          {activePage === "roles" && permissions.has("roles.view") ? <RolesPage user={user} /> : null}
          {activePage === "my-month" && user.employee_profile_id && permissions.has("tasks.view_own") ? <MyMonthPage /> : null}
          {activePage === "my-week" && user.employee_profile_id && permissions.has("tasks.view_own") ? <MyWeekPage /> : null}
          {activePage === "presence" && permissions.has("presence.record_own") ? <PresencePage /> : null}
          {activePage === "online-users" && permissions.has("presence.view_all") ? <OnlineUsersPage /> : null}
          {activePage === "my-details" ? (
            <MyDetailsPage
              onSaved={({ first_name, last_name }) => setUser((current) => ({ ...current, first_name, last_name }))}
            />
          ) : null}
          {activePage === "company-calendar" ? <CompanyCalendarPage /> : null}
          {activePage === "leave" && (
            permissions.has("leave.view_own")
            || permissions.has("leave.view_team")
            || permissions.has("leave.view_all")
          ) ? (
            <LeavePage
              canApply={permissions.has("leave.apply")}
              canReviewTeam={permissions.has("leave.review_team")}
              canReviewAll={permissions.has("leave.review_all")}
            />
          ) : null}
          {activePage === "daily-work" && (
            permissions.has("daily_work.view_own")
            || permissions.has("daily_work.view_team")
            || permissions.has("daily_work.view_all")
          ) ? (
            <DailyWorkPage
              canCreateOwn={permissions.has("daily_work.create_own")}
              canReviewTeam={permissions.has("daily_work.review_team")}
              canReviewAll={permissions.has("daily_work.review_all")}
            />
          ) : null}
          {activePage === "my-attendance" && user.employee_profile_id && permissions.has("attendance.view_own") ? (
            <MyAttendancePage />
          ) : null}
          {activePage === "team-work" && permissions.has("tasks.view_team") ? (
            <SupervisorWorkPage canReview={permissions.has("tasks.review")} />
          ) : null}
          {activePage === "attendance" && (
            permissions.has("attendance.view_own")
            || permissions.has("attendance.view_team")
            || permissions.has("attendance.view_all")
            || permissions.has("attendance.manage")
          ) ? <AttendancePage canManage={permissions.has("attendance.manage")} /> : null}
          {activePage === "daily-attendance" && permissions.has("attendance.manage") ? (
            <DailyAttendancePage />
          ) : null}
          {activePage === "evaluations" && (
            permissions.has("evaluations.manage") || permissions.has("evaluations.unlock")
          ) ? (
            <SupervisorEvaluationsPage
              canManage={permissions.has("evaluations.manage")}
              canUnlock={permissions.has("evaluations.unlock")}
            />
          ) : null}
          {activePage === "my-performance" && user.employee_profile_id && permissions.has("evaluations.view_own") ? (
            <MyPerformancePage user={user} />
          ) : null}
          {activePage === "dashboard" && (
            permissions.has("reports.view_own")
            || permissions.has("reports.view_team")
            || permissions.has("reports.view_all")
          ) ? (
            <div className="space-y-6">
              <Suspense fallback={<Skeleton className="panel" label="Loading dashboard…" rows={5} />}>
                <DashboardPage>
                  {permissions.has("presence.record_own") && <PresenceCard />}
                  {permissions.has("presence.view_all") && <OnlineSummary onOpen={() => setPage("online-users")} />}
                </DashboardPage>
              </Suspense>
            </div>
          ) : null}
          {activePage === "evaluation-settings" && permissions.has("evaluations.manage_settings") ? (
            <EvaluationSettingsPage />
          ) : null}
          {activePage === "audit-log" && (
            permissions.has("audit_logs.view") || permissions.has("audit_logs.view_all")
          ) ? <AuditLogPage /> : null}
          {activePage === "workspace" && (
            <section className="panel">
              <p className="eyebrow">Your workspace</p>
              <h2 className="mt-2 text-2xl font-semibold">Welcome, {user.first_name || user.username}</h2>
              <p className="mt-2 max-w-xl text-slate-600">
                Use the navigation to open the work planning tools available to your role.
              </p>
            </section>
          )}
        </main>
        <footer className="px-4 pb-24"><Credit /></footer>
      </div>
      <ChatWidget pageTitle={visibleNavigation.find((item) => item.id === activePage)?.label} />
      <ConfirmDialog />
      <ToastViewport />
    </div>
  );
}
