from django.urls import path

from review.views import ReviewQueueView, TaskReviewView

urlpatterns = [
    path("queue/", ReviewQueueView.as_view(), name="review-queue"),
    path("tasks/<int:task_id>/", TaskReviewView.as_view(), name="task-review"),
]
