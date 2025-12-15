from rest_framework import serializers

class InitiateSessionSerializer(serializers.Serializer):
    user_uuid = serializers.CharField(max_length=255, required=True)