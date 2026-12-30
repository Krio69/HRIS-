from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db import transaction
from django.db.models.functions import Lower

from accounts.email_utils import normalize_organization_email


class HRISUserManager(DjangoUserManager):
    def create_user(self, username=None, email=None, password=None, **extra_fields):
        if not email:
            raise ValidationError({"email": "Organization email is required."})
        normalized_email = normalize_organization_email(email)
        extra_fields.pop("username", None)
        return super().create_user(
            username=normalized_email,
            email=normalized_email,
            password=password,
            **extra_fields,
        )

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        if not email:
            raise ValidationError({"email": "Organization email is required."})
        username = normalize_organization_email(email)
        extra_fields.pop("username", None)
        extra_fields.setdefault("role", "admin")
        user = super().create_superuser(username, email, password, **extra_fields)
        from django.contrib.auth.models import Group

        super_user_group = Group.objects.filter(name="Super User").first()
        if super_user_group:
            user.groups.add(super_user_group)
            from audit.services import record_event

            record_event(
                actor=None,
                action="account.groups_changed",
                subject=user,
                details={"added": ["Super User"], "removed": []},
            )
        return user


class User(AbstractUser):
    class Role(models.TextChoices):
        INTERN = "intern", "Intern"
        ELUCIDATOR = "elucidator", "Elucidator"
        SUPERVISOR = "supervisor", "Supervisor"
        ADMIN = "admin", "Super User/Admin"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.INTERN)
    username = models.CharField(max_length=254, unique=True)
    email = models.EmailField("organization email", max_length=254, blank=True)
    can_manage_attendance = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=True)
    email_verified = models.BooleanField(default=False)
    # Set when an account with history is deleted: hidden and blocked, records kept.
    deleted_at = models.DateTimeField(null=True, blank=True, editable=False)
    objects = HRISUserManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="unique_normalized_organization_email",
            ),
            models.UniqueConstraint(
                Lower("username"),
                name="unique_normalized_username",
            ),
        ]
        permissions = (
            ("users_view", "Can view all user accounts"),
            ("users_view_own", "Can view own user profile"),
            ("users_create", "Can create user accounts"),
            ("users_update", "Can update user accounts"),
            ("users_deactivate", "Can deactivate user accounts"),
            ("users_reset_password", "Can reset user passwords"),
            ("profiles_view", "Can view employee profiles"),
            ("profiles_view_sensitive", "Can view PAN, bank and identification details"),
            ("profiles_review", "Can approve or request corrections to employee profiles"),
            ("profiles_manage_employment", "Can update employment information"),
            ("roles_view", "Can view roles"),
            ("roles_create", "Can create roles"),
            ("roles_update", "Can update roles"),
            ("roles_assign", "Can assign operational roles"),
            ("roles_manage_permissions", "Can manage role permissions"),
            ("organisation_view", "Can view organisation data"),
            ("organisation_manage_departments", "Can manage departments"),
            ("organisation_manage_designations", "Can manage designations"),
            ("organisation_assign_supervisor", "Can assign supervisors"),
            ("organisation_supervise", "Can access assigned supervisees"),
            ("organisation_view_department_scope", "Can access department-scoped data"),
            ("tasks_create", "Can create tasks"),
            ("tasks_assign", "Can assign tasks"),
            ("tasks_update_own", "Can update own tasks"),
            ("tasks_submit", "Can submit tasks"),
            ("tasks_review", "Can review tasks"),
            ("tasks_view_own", "Can view own tasks"),
            ("tasks_view_team", "Can view team tasks"),
            ("tasks_view_all", "Can view all tasks"),
            ("attendance_view_own", "Can view own attendance"),
            ("attendance_view_team", "Can view team attendance"),
            ("attendance_view_all", "Can view all attendance"),
            ("attendance_manage", "Can manage attendance"),
            ("presence_record_own", "Can record own online check-in and check-out"),
            ("presence_view_all", "Can view all employee presence records"),
            ("calendar_manage", "Can manage company holidays"),
            ("leave_view_own", "Can view own leave requests"),
            ("leave_apply", "Can submit leave requests"),
            ("leave_cancel_own", "Can cancel own pending leave requests"),
            ("leave_view_team", "Can view scoped team leave requests"),
            ("leave_review_team", "Can review assigned team leave requests"),
            ("leave_view_all", "Can view all leave requests"),
            ("leave_review_all", "Can review all leave requests"),
            ("daily_work_view_own", "Can view own daily work"),
            ("daily_work_create_own", "Can create daily work entries"),
            ("daily_work_update_own", "Can update own daily work drafts"),
            ("daily_work_submit_own", "Can submit own daily work"),
            ("daily_work_view_team", "Can view scoped team daily work"),
            ("daily_work_review_team", "Can review assigned team daily work"),
            ("daily_work_view_all", "Can view all daily work"),
            ("daily_work_review_all", "Can review all daily work"),
            ("evaluations_view_own", "Can view own evaluations"),
            ("evaluations_view_team", "Can view team evaluations"),
            ("evaluations_view_all", "Can view all evaluations"),
            ("evaluations_manage", "Can manage evaluations"),
            ("evaluations_finalise", "Can finalise evaluations"),
            ("evaluations_unlock", "Can unlock evaluations"),
            ("evaluations_manage_settings", "Can manage evaluation settings"),
            ("reports_view_own", "Can view own reports"),
            ("reports_view_team", "Can view team reports"),
            ("reports_view_all", "Can view all reports"),
            ("reports_export", "Can export reports"),
            ("audit_logs_view", "Can view relevant audit logs"),
            ("audit_logs_view_all", "Can view all audit logs"),
        )

    @transaction.atomic
    def save(self, *args, **kwargs) -> None:
        if self._state.adding:
            try:
                self.email = normalize_organization_email(self.email)
            except ValidationError:
                raise
            self.username = self.email
        if self.pk:
            original = type(self).objects.filter(pk=self.pk).values(
                "username", "email", "is_superuser", "is_active"
            ).first()
            original_username = original["username"] if original else None
            if original_username is not None and original_username != self.username:
                raise ValidationError({"username": "Usernames cannot be changed."})
            if original and original["email"] != self.email:
                self.email = normalize_organization_email(self.email)
            if (
                original
                and original["is_superuser"]
                and original["is_active"]
                and (not self.is_superuser or not self.is_active)
            ):
                active_superusers = list(
                    type(self).objects.select_for_update()
                    .filter(is_active=True, is_superuser=True)
                    .order_by("pk")
                    .values_list("pk", flat=True)
                )
                if len(active_superusers) <= 1:
                    raise ValidationError(
                        "The last active system administrator cannot lose administrator access."
                    )
        super().save(*args, **kwargs)


class EmployeeProfile(models.Model):
    class EmployeeType(models.TextChoices):
        INTERN = "intern", "Intern"
        ELUCIDATOR = "elucidator", "Elucidator"
        EMPLOYEE = "employee", "Employee"

    class EmploymentStatus(models.TextChoices):
        PROBATION = "probation", "Probation"
        PERMANENT = "permanent", "Permanent"
        CONTRACT = "contract", "Contract"
        INTERNSHIP = "internship", "Internship"
        RESIGNED = "resigned", "Resigned"
        TERMINATED = "terminated", "Terminated"

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="employee_profile")
    department = models.ForeignKey(
        "organisation.Department",
        on_delete=models.PROTECT,
        related_name="employees",
        null=True,
        blank=True,
    )
    designation = models.ForeignKey(
        "organisation.Designation",
        on_delete=models.PROTECT,
        related_name="employees",
        null=True,
        blank=True,
    )
    started_on = models.DateField(null=True, blank=True)
    # Empty is stored as null so that the unique rule ignores unassigned IDs.
    employee_id = models.CharField("employee ID", max_length=30, unique=True, null=True, blank=True)
    employment_status = models.CharField(
        max_length=20,
        choices=EmploymentStatus.choices,
        blank=True,
        default="",
    )
    employee_type = models.CharField(
        max_length=20,
        choices=EmployeeType.choices,
        null=True,
        blank=True,
    )

    def __str__(self) -> str:
        return self.user.get_full_name() or self.user.username


class PersonalDetails(models.Model):
    """Personal information maintained by the user, and the profile's one review status."""

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted for Review"
        APPROVED = "approved", "Approved"
        CHANGES_REQUESTED = "changes_requested", "Changes Requested"

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="personal_details")
    personal_email = models.EmailField(max_length=254, blank=True)
    contact_number = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=300, blank=True)
    about = models.TextField(max_length=1000, blank=True)
    # The remaining form fields; accounts/profile_fields.py defines and validates them.
    data = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    hr_note = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="reviewed_profiles",
        null=True,
        blank=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "personal details"

    def __str__(self) -> str:
        return f"Personal details for {self.user_id}"


class EmployeeOverview(models.Model):
    """Sensitive PAN, bank and identification details, kept apart from PersonalDetails.

    Review status lives only on PersonalDetails, so the two can never disagree.
    """

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="employee_overview")
    data = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "employee overviews"

    def __str__(self) -> str:
        return f"Employee overview for {self.user_id}"


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="password_reset_otps",
    )
    otp_digest = models.CharField(max_length=64)
    salt = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)
    invalidated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(consumed_at__isnull=True, invalidated_at__isnull=True),
                name="one_active_password_reset_otp_per_user",
            ),
        ]
