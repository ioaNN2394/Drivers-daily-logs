from rest_framework import serializers


class LocationInputSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=255)
    latitude = serializers.FloatField(required=False, allow_null=True)
    longitude = serializers.FloatField(required=False, allow_null=True)


class TripPlanRequestSerializer(serializers.Serializer):
    current_location = serializers.CharField(max_length=255)
    pickup_location = serializers.CharField(max_length=255)
    dropoff_location = serializers.CharField(max_length=255)
    current_cycle_used_hours = serializers.FloatField(min_value=0, max_value=70)
    start_time = serializers.DateTimeField(required=False, allow_null=True)

    driver_name = serializers.CharField(required=False, allow_blank=True, default="")
    driver_number = serializers.RegexField(
        regex=r"^\d{7}$",
        required=False,
        allow_blank=True,
        default="",
        error_messages={
            "invalid": "Driver number must be exactly 7 numeric digits.",
        },
    )
    co_driver_name = serializers.CharField(required=False, allow_blank=True, default="")
    carrier_name = serializers.CharField(required=False, allow_blank=True, default="")
    carrier_address = serializers.CharField(required=False, allow_blank=True, default="")
    vehicle_numbers = serializers.CharField(required=False, allow_blank=True, default="")
    commodity = serializers.CharField(required=False, allow_blank=True, default="")
    load_number = serializers.CharField(required=False, allow_blank=True, default="")

    cycle_type = serializers.ChoiceField(
        choices=["70_8", "60_7"], required=False, default="70_8"
    )
    adverse_driving = serializers.BooleanField(required=False, default=False)
    use_sleeper_berth = serializers.BooleanField(required=False, default=False)
