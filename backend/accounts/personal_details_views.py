from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import Http404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import EmployeeProfile, PersonalDetails, User
from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.personal_details_services import (
    ProfileStateError,
    employment_values,
    profile_history,
    profile_payload,
    profile_queryset,
    profile_status,
    profile_values,
    review_profile,
    save_personal_details,
    search_profiles,
    submit_profile,
    update_employment,
)
from accounts.profile_fields import completion
from accounts.role_services import has_permission
from organisation.models import Department, Designation


class ProfileAPIView(APIView):
    """Turn service-layer validation errors into 400 and 409 responses."""

    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def handle_exception(self, exc):
        if isinstance(exc, ProfileStateError):
            return Response({"detail": exc.messages[0]}, status=status.HTTP_409_CONFLICT)
        if isinstance(exc, DjangoValidationError):
            errors = exc.message_dict if hasattr(exc, "error_dict") else {"detail": exc.messages}
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        # Bank and identification data must not stay in a shared browser's cache.
        response["Cache-Control"] = "no-store"
        return response


class MyPersonalDetailsView(ProfileAPIView):
    """Read and save only the signed-in user's own details."""

    def get(self, request):
        user = profile_queryset().get(pk=request.user.pk)
        return Response(profile_payload(user, include_sensitive=True))

    def put(self, request):
        if not isinstance(request.data, dict):
            raise serializers.ValidationError({"detail": "Send the profile fields as an object."})
        user = save_personal_details(actor=request.user, values=request.data)
        return Response(profile_payload(user, include_sensitive=True))


class SubmitMyPersonalDetailsView(ProfileAPIView):
    def post(self, request):
        user = submit_profile(actor=request.user)
        return Response(profile_payload(user, include_sensitive=True))


class HRProfileAPIView(ProfileAPIView):
    permission_classes = [*ProfileAPIView.permission_classes, HasRequiredPermission]
    required_permission = "profiles.view"

    @staticmethod
    def _get_user(user_id: int) -> User:
        user = profile_queryset().filter(pk=user_id).first()
        if user is None:
            raise Http404
        return user

    @staticmethod
    def _detail(request, user: User) -> Response:
        profile = getattr(user, "employee_profile", None)

        def options(model, current_id):
            # Keep a retired entry selectable for the employee who still has it.
            return list(model.objects.filter(Q(is_active=True) | Q(pk=current_id)).values("id", "name"))

        return Response(
            {
                "id": user.pk,
                "name": user.get_full_name() or user.username,
                **profile_payload(
                    user,
                    include_sensitive=has_permission(request.user, "profiles.view_sensitive"),
                ),
                "is_self": user.pk == request.user.pk,
                "employment_options": {
                    "departments": options(Department, profile.department_id if profile else None),
                    "designations": options(Designation, profile.designation_id if profile else None),
                    "employee_types": EmployeeProfile.EmployeeType.choices,
                    "employment_statuses": EmployeeProfile.EmploymentStatus.choices,
                },
            }
        )


class EmployeeProfilesView(HRProfileAPIView):
    def get(self, request):
        wanted = request.query_params.get("status", "").strip()
        if wanted and wanted not in PersonalDetails.Status.values:
            raise serializers.ValidationError({"status": "Unknown profile status."})
        users = search_profiles(search=request.query_params.get("search", "").strip(), status=wanted)
        rows = []
        for user in users:
            employment = employment_values(user)
            current = PersonalDetails.Status(profile_status(user))
            rows.append(
                {
                    "id": user.pk,
                    "name": user.get_full_name() or user.username,
                    "email": user.email,
                    "is_active": user.is_active,
                    "employee_id": employment["employee_id"],
                    "department": (employment["department"] or {}).get("name", ""),
                    "designation": (employment["designation"] or {}).get("name", ""),
                    "status": current.value,
                    "status_label": current.label,
                    "percent": completion(profile_values(user))["percent"],
                }
            )
        return Response({"results": rows, "statuses": PersonalDetails.Status.choices})


class EmployeeProfileDetailView(HRProfileAPIView):
    def get(self, request, user_id: int):
        return self._detail(request, self._get_user(user_id))


class EmployeeProfileHistoryView(HRProfileAPIView):
    def get(self, request, user_id: int):
        return Response(profile_history(self._get_user(user_id)))


class ReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=("approve", "request_changes"))
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    # The submission the reviewer is looking at, so a newer one is never approved unseen.
    submitted_at = serializers.DateTimeField()


class EmployeeProfileReviewView(HRProfileAPIView):
    required_permission = "profiles.review"

    def post(self, request, user_id: int):
        self._get_user(user_id)
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        review_profile(
            actor=request.user,
            target_id=user_id,
            approve=data["decision"] == "approve",
            note=data["note"],
            submitted_at=data["submitted_at"],
        )
        return self._detail(request, self._get_user(user_id))


class EmploymentSerializer(serializers.Serializer):
    employee_id = serializers.CharField(max_length=30, required=False, allow_blank=True, allow_null=True)
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), required=False, allow_null=True
    )
    designation = serializers.PrimaryKeyRelatedField(
        queryset=Designation.objects.all(), required=False, allow_null=True
    )
    started_on = serializers.DateField(required=False, allow_null=True)
    employee_type = serializers.ChoiceField(
        choices=EmployeeProfile.EmployeeType.choices, required=False, allow_null=True
    )
    employment_status = serializers.ChoiceField(
        choices=EmployeeProfile.EmploymentStatus.choices, required=False, allow_blank=True
    )

    def validate_employee_id(self, value):
        return value or None


class EmployeeEmploymentView(HRProfileAPIView):
    required_permission = "profiles.manage_employment"

    def patch(self, request, user_id: int):
        self._get_user(user_id)
        serializer = EmploymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        update_employment(actor=request.user, target_id=user_id, changes=serializer.validated_data)
        return self._detail(request, self._get_user(user_id))
