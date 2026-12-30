from django.db import models, transaction


class CalendarMonth(models.Model):
    bs_year = models.PositiveSmallIntegerField()
    month_number = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=20)
    ad_start = models.DateField()
    ad_end = models.DateField()

    class Meta:
        ordering = ["bs_year", "month_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["bs_year", "month_number"],
                name="unique_bs_calendar_month",
            ),
            models.CheckConstraint(
                condition=models.Q(month_number__gte=1, month_number__lte=12),
                name="calendar_month_number_1_to_12",
            ),
            models.CheckConstraint(
                condition=models.Q(ad_end__gte=models.F("ad_start")),
                name="calendar_month_end_on_or_after_start",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} {self.bs_year}"


class Holiday(models.Model):
    ad_date = models.DateField(unique=True)
    name = models.CharField(max_length=120)
    notes = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["ad_date"]

    def save(self, *args, **kwargs) -> None:
        """Keep the calendar day link correct for API, admin and import changes."""
        with transaction.atomic():
            super().save(*args, **kwargs)
            CalendarDay.objects.filter(holiday=self).exclude(ad_date=self.ad_date).update(
                holiday=None
            )
            CalendarDay.objects.filter(ad_date=self.ad_date).update(holiday=self)

    def __str__(self) -> str:
        return f"{self.name} ({self.ad_date})"


class CalendarDay(models.Model):
    class Weekday(models.IntegerChoices):
        SUNDAY = 0, "Sunday"
        MONDAY = 1, "Monday"
        TUESDAY = 2, "Tuesday"
        WEDNESDAY = 3, "Wednesday"
        THURSDAY = 4, "Thursday"
        FRIDAY = 5, "Friday"
        SATURDAY = 6, "Saturday"

    ad_date = models.DateField(unique=True)
    bs_year = models.PositiveSmallIntegerField()
    bs_month = models.ForeignKey(CalendarMonth, on_delete=models.PROTECT, related_name="days")
    bs_day = models.PositiveSmallIntegerField()
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    is_weekend = models.BooleanField(default=False)
    holiday = models.OneToOneField(
        Holiday,
        on_delete=models.SET_NULL,
        related_name="calendar_day",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["ad_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["bs_year", "bs_month", "bs_day"],
                name="unique_bs_calendar_day",
            ),
        ]

    @property
    def holiday_name(self) -> str:
        return self.holiday.name if self.holiday_id else ""

    def __str__(self) -> str:
        return f"{self.bs_year}-{self.bs_month.month_number:02}-{self.bs_day:02}"


class CalendarWeek(models.Model):
    bs_year = models.PositiveSmallIntegerField()
    week_number = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    end_date = models.DateField()

    class Meta:
        ordering = ["bs_year", "week_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["bs_year", "week_number"],
                name="unique_bs_calendar_week",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="calendar_week_end_on_or_after_start",
            ),
        ]

    def __str__(self) -> str:
        return f"Week {self.week_number}, {self.bs_year}"
