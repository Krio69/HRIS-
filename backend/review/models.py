from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ReviewRecord(models.Model):
    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        UNSATISFACTORY = "isnt_satisfactory", "Isn't Satisfactory"
        REDO = "redo", "Re-Do"

    task = models.ForeignKey(
        "planning.Task",
        on_delete=models.PROTECT,
        related_name="review_records",
    )
    revision_number = models.PositiveSmallIntegerField()
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="task_reviews",
    )
    decision = models.CharField(max_length=24, choices=Decision.choices)
    comment = models.TextField(max_length=2000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Review records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Review records are append-only.")
