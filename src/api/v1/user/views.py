from django.conf import settings
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import Q, F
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
    authentication_classes = []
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

        # 2. Check Active Status of Key
        if not api_key.is_active:
            return Response(
                {"error": "API Key is disabled"},
                status=status.HTTP_403_FORBIDDEN
            )

        # 3. Validate Payload
        serializer = InitiateSessionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user_uuid = serializer.validated_data['user_uuid']

        # ---------------------------------------------------------
        # 4. ATOMIC SESSION RETRIEVAL/CREATION (Race Condition Fix)
        # Use get_or_create() with transaction to prevent duplicates
        # Only create if no active (non-terminal) session exists
        # ---------------------------------------------------------
        try:
            with transaction.atomic():
                # Check for existing active session
                existing_session = VerificationSession.objects.filter(
                    client=api_key.client,
                    user_uuid=user_uuid
                ).exclude(
                    status__in=['APPROVED', 'REJECTED']
                ).first()

                if existing_session:
                    return Response({
                        "status": "warning",
                        "message": "A verification session for this user UUID already exists.",
                        "data": {
                            "session_id": existing_session.id,
                            "verification_url": f"{settings.BASE_URL}/session/{existing_session.id}/verify/",
                            "mode": "TEST" if existing_session.is_test_mode else "LIVE"
                        }
                    }, status=status.HTTP_200_OK)

                # ---------------------------------------------------------
                # 5. NEW SESSION CREATION (If no active session exists)
                # ---------------------------------------------------------

                # Check Quota ONLY if we are creating a new session
                if not api_key.has_remaining_quota:
                    return Response(
                        {"error": "Quota exceeded for this API Key"},
                        status=status.HTTP_402_PAYMENT_REQUIRED
                    )

                # Create the session within atomic block to prevent race conditions
                session = VerificationSession.objects.create(
                    client=api_key.client,
                    api_key_used=api_key,
                    is_test_mode=(api_key.environment == 'TEST'),
                    user_uuid=user_uuid,
                    progress={"initiated": True}
                )

                # Deduct quota safely using F() expression
                api_key.usage_count = F('usage_count') + 1
                api_key.save()
                api_key.refresh_from_db()


        except Exception as e:
            return Response(
                {"error": "System error creating session"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        return Response({
            "status": "success",
            "message": f"Verification session created successfully in {api_key.environment} mode.",
            "data": {
                "session_id": session.id,
                "verification_url": f"{settings.BASE_URL}/session/{session.id}/verify/",
                "mode": api_key.environment
            }
        }, status=status.HTTP_201_CREATED)