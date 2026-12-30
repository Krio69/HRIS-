from django.urls import path

from planning.views import (
    CalendarMonthsView,
    CalendarWeeksView,
    DailyWorkEntriesView,
    DailyWorkEntryDetailView,
    DailyWorkEntrySubmitView,
    DailyWorkReviewQueueView,
    DailyWorkReviewView,
    MonthlyPlanDetailView,
    MonthlyPlanItemsView,
    MonthlyPlansView,
    TaskCarryForwardView,
    TaskDetailView,
    TaskProgressView,
    TaskSubmitView,
    TasksView,
    TodoItemDetailView,
    WeeklyPlansView,
)

urlpatterns = [
    path("calendar-months/", CalendarMonthsView.as_view(), name="planning-calendar-months"),
    path("calendar-weeks/", CalendarWeeksView.as_view(), name="planning-calendar-weeks"),
    path("daily-work/entries/", DailyWorkEntriesView.as_view(), name="daily-work-entries"),
    path(
        "daily-work/entries/<int:entry_id>/",
        DailyWorkEntryDetailView.as_view(),
        name="daily-work-entry-detail",
    ),
    path(
        "daily-work/entries/<int:entry_id>/submit/",
        DailyWorkEntrySubmitView.as_view(),
        name="daily-work-entry-submit",
    ),
    path(
        "daily-work/review-queue/",
        DailyWorkReviewQueueView.as_view(),
        name="daily-work-review-queue",
    ),
    path(
        "daily-work/submissions/<int:submission_id>/review/",
        DailyWorkReviewView.as_view(),
        name="daily-work-review",
    ),
    path("monthly-plans/", MonthlyPlansView.as_view(), name="monthly-plans"),
    path("monthly-plans/<int:plan_id>/", MonthlyPlanDetailView.as_view(), name="monthly-plan-detail"),
    path(
        "monthly-plans/<int:plan_id>/<str:item_type>/",
        MonthlyPlanItemsView.as_view(),
        name="monthly-plan-items",
    ),
    path("todo-items/<int:todo_id>/", TodoItemDetailView.as_view(), name="todo-item-detail"),
    path("weekly-plans/", WeeklyPlansView.as_view(), name="weekly-plans"),
    path("tasks/", TasksView.as_view(), name="tasks"),
    path("tasks/<int:task_id>/", TaskDetailView.as_view(), name="task-detail"),
    path("tasks/<int:task_id>/submit/", TaskSubmitView.as_view(), name="task-submit"),
    path("tasks/<int:task_id>/progress/", TaskProgressView.as_view(), name="task-progress"),
    path(
        "tasks/<int:task_id>/carry-forward/",
        TaskCarryForwardView.as_view(),
        name="task-carry-forward",
    ),
]
