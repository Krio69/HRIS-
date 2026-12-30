from rest_framework import serializers

from review.models import ReviewRecord


class ReviewRecordSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()
    decision_label = serializers.CharField(source="get_decision_display", read_only=True)

    class Meta:
        model = ReviewRecord
        fields = (
            "id",
            "revision_number",
            "reviewer_name",
            "decision",
            "decision_label",
            "comment",
            "created_at",
        )

    def get_reviewer_name(self, record):
        return record.reviewer.get_full_name() or record.reviewer.username
