from django.urls import path

from evaluation.views import (
    EmployeePerformanceView,
    EvaluationConfigView,
    EvaluationOptionsView,
    MonthlyEvaluationDetailView,
    MonthlyEvaluationFinaliseView,
    MonthlyEvaluationUnlockView,
    MonthlyEvaluationView,
    MonthlyEvaluationWorkbenchView,
)

urlpatterns = [
    path("options/", EvaluationOptionsView.as_view(), name="evaluation-options"),
    path("configuration/", EvaluationConfigView.as_view(), name="evaluation-configuration"),
    path("performance/", EmployeePerformanceView.as_view(), name="employee-performance"),
    path("monthly/", MonthlyEvaluationView.as_view(), name="monthly-evaluations"),
    path("monthly/workbench/", MonthlyEvaluationWorkbenchView.as_view(), name="monthly-evaluation-workbench"),
    path("monthly/<int:evaluation_id>/", MonthlyEvaluationDetailView.as_view(), name="monthly-evaluation-detail"),
    path("monthly/<int:evaluation_id>/finalise/", MonthlyEvaluationFinaliseView.as_view(), name="monthly-evaluation-finalise"),
    path("monthly/<int:evaluation_id>/unlock/", MonthlyEvaluationUnlockView.as_view(), name="monthly-evaluation-unlock"),
]
