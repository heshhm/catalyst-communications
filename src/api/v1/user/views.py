import core.settings as st
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from src.services.user.models import APIKey, VerificationSession
from .serializers import InitiateSessionSerializer


class InitiateVerificationView(APIView):
    """
    Endpoint: POST /api/v1/initiate/
    Headers: X-API-KEY: <your_secret_key>
    Payload: {"user_uuid": "client_user_123"}
    """
    authentication_classes = []  # We handle custom API Key auth manually here
    permission_classes = []

    def post(self, request):
        # 1. Validate API Key
        key_header = request.headers.get('X-API-KEY')
        if not key_header:
            return Response(
                {"error": "Missing X-API-KEY header"},
                status=status.HTTP_401_UNAUTHORIZED
            )

        try:
            api_key = APIKey.objects.select_related('client').get(key=key_header)
        except APIKey.DoesNotExist:
            return Response(
                {"error": "Invalid API Key"},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # 2. Check Active Status & Quota
        if not api_key.is_active:
            return Response(
                {"error": "API Key is disabled"},
                status=status.HTTP_403_FORBIDDEN
            )

        if not api_key.has_remaining_quota:
            return Response(
                {"error": "Quota exceeded for this API Key"},
                status=status.HTTP_402_PAYMENT_REQUIRED
            )

        # 3. Validate Payload
        serializer = InitiateSessionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user_uuid = serializer.validated_data['user_uuid']

        # 4. Atomic Transaction: Create Session & Deduct Quota
        try:
            with transaction.atomic():
                # Create the session
                session = VerificationSession.objects.create(
                    client=api_key.client,
                    api_key_used=api_key,
                    is_test_mode=(api_key.environment == 'TEST'),
                    user_uuid=user_uuid,
                    progress={"initiated": True}
                )

                # Deduct quota (increment usage)
                # We use F() expression to avoid race conditions
                from django.db.models import F
                api_key.usage_count = F('usage_count') + 1
                api_key.save()

                # Refresh to get the actual int value if needed later,
                # but not strictly necessary for the response.

        except Exception as e:
            return Response(
                {"error": "System error creating session"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # 5. Construct the Response
        verification_link = f"{st.BASE_URL}/verify/session/{session.id}"

        return Response({
            "status": "success",
            "data": {
                "session_id": session.id,
                "verification_url": verification_link,
                "mode": api_key.environment
            }
        }, status=status.HTTP_201_CREATED)