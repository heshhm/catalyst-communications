import base64
import logging

from django.db import transaction
from django.shortcuts import render
from django.core.files.base import ContentFile
from django.http import JsonResponse
from django.core.exceptions import ValidationError
from .models import VerificationSession, SessionImage
from django.views import View

logger = logging.getLogger(__name__)




class VerifySessionView(View):
    def get_session(self, token):
        # We try to get the session. If not found or invalid, return None
        try:
            return VerificationSession.objects.get(id=token)
        except (VerificationSession.DoesNotExist, ValueError, ValidationError):
            return None

    def get(self, request, token):
        session = self.get_session(token)

        # 1. Invalid Session -> Error Page
        if not session:
            return render(request, "user/session_error.html")

        # 1b. Terminal/Pending states -> Status page
        status_map = {
            "APPROVED": {
                "headline": "Verification Approved",
                "body": "Your identity verification has been approved.",
                "state": "success",
            },
            "REJECTED": {
                "headline": "Verification Rejected",
                "body": "We could not verify your identity. Please contact support or try again.",
                "state": "error",
            },
            "COMPLETED_PENDING_MANUAL_VERIFICATION": {
                "headline": "Verification In Progress",
                "body": "Your documents have been submitted and are under review.",
                "state": "warning",
            },
        }

        if session.status in status_map:
            status_info = status_map[session.status]
            return render(request, "user/session_status.html", status_info)

        # 2. Logic: Where is the user in the flow?
        progress = session.progress

        # A. Intro Not Seen -> Show Intro
        if not progress.get('intro_seen'):
            return render(request, "user/session_intro.html", {
                "session_token": token,
                "current_step": "intro",
                "is_test_mode": session.is_test_mode
            })

        # B. ID Not Uploaded -> Show Step 1
        if not progress.get('id_complete'):
            return render(request, "user/step_1_document.html", {
                "session_token": token,
                "current_step": "document",
                "is_test_mode": session.is_test_mode
            })

        # C. Face Not Uploaded -> Show Step 2
        if not progress.get('face_complete'):
            return render(request, "user/step_2_selfie.html", {
                "session_token": token,
                "current_step": "selfie",
                "is_test_mode": session.is_test_mode
            })

        # D. Everything Done -> Show Success (Re-using Step 2 template but forcing success view)
        # We can pass a context variable to force the success state immediately
        return render(request, "user/step_2_selfie.html", {
            "session_token": token,
            "force_success": True,
            "current_step": "complete",
            "is_test_mode": session.is_test_mode
        })

    def post(self, request, token):
        """
        Handles AJAX data submissions from the frontend steps.
        """
        session = self.get_session(token)
        if not session:
            return JsonResponse({"error": "Invalid Session"}, status=400)

        data = request.POST
        step = data.get('step')  # We will add this to the JS fetch call

        # --- ACTION: START (Intro Page) ---
        if step == 'start_flow':
            session.progress['intro_seen'] = True
            session.save()
            return JsonResponse({"status": "success"})

        # --- ACTION: UPLOAD DOCUMENTS (Step 1) ---
        if step == 'document_upload':
            # 1. Decode Base64 Images
            front_data = data.get('front_image')  # Expecting "data:image/jpeg;base64,..."
            back_data = data.get('back_image')
            doc_type = data.get('document_type')

            try:
                with transaction.atomic():
                    # Save images first - raise exceptions to trigger rollback
                    if front_data:
                        if not self.save_base64_image(session, front_data, 'ID_CARD', 'front'):
                            raise ValueError("Failed to save front image")
                    
                    if back_data:
                        if not self.save_base64_image(session, back_data, 'ID_CARD', 'back'):
                            raise ValueError("Failed to save back image")

                    # 2. Only update Progress AFTER images are successfully saved
                    session.progress['id_complete'] = True
                    session.progress['document_type'] = doc_type
                    session.status = 'CAPTURING'
                    session.save()

            except ValueError as e:
                logger.warning(f"Validation error in document upload for session {token}: {e}")
                return JsonResponse({"error": str(e)}, status=400)
            except Exception as e:
                logger.error(f"Error processing document upload for session {token}: {e}", exc_info=True)
                return JsonResponse({"error": "Error processing upload"}, status=500)

            return JsonResponse({"status": "success"})

        # --- ACTION: UPLOAD SELFIE (Step 2) ---
        if step == 'selfie_upload':
            selfie_data = data.get('selfie_image')

            try:
                with transaction.atomic():
                    # Save image first - raise exceptions to trigger rollback
                    if not selfie_data:
                        raise ValueError("No selfie image provided")
                    
                    if not self.save_base64_image(session, selfie_data, 'FACE', 'selfie'):
                        raise ValueError("Failed to save selfie image")

                    # 2. Only update Progress & Finalize AFTER image is successfully saved
                    session.progress['face_complete'] = True
                    session.status = 'COMPLETED_PENDING_MANUAL_VERIFICATION'
                    session.save()

                    # TRIGGER YOUR WEBHOOK/SIGNAL HERE LATER

            except ValueError as e:
                logger.warning(f"Validation error in selfie upload for session {token}: {e}")
                return JsonResponse({"error": str(e)}, status=400)
            except Exception as e:
                logger.error(f"Error processing selfie upload for session {token}: {e}", exc_info=True)
                return JsonResponse({"error": "Error processing upload"}, status=500)

            return JsonResponse({"status": "success"})

        return JsonResponse({"error": "Unknown step"}, status=400)

    def save_base64_image(self, session, base64_string, category, filename_suffix):
        """
        Helper to convert base64 to Django File and save.
        
        Returns:
            True if image was saved successfully, False otherwise
        """
        # Configuration
        MAX_SIZE_MB = 10
        ALLOWED_MIME_TYPES = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp']
        
        try:

            # Check existing images count for category limits
            existing_count = SessionImage.objects.filter(
                session=session,
                category=category
            ).count()

            if category == 'ID_CARD' and existing_count >= 2:
                logger.warning(f"ID card limit reached for session {session.id}")
                return False

            if category == 'FACE' and existing_count >= 1:
                logger.warning(f"Face image already exists for session {session.id}")
                return False

            # Validate base64 string format
            if not base64_string or ';base64,' not in base64_string:
                logger.warning(f"Invalid base64 format for {filename_suffix}, session {session.id}")
                return False

            format_part, imgstr = base64_string.split(';base64,')
            
            # Validate format parts exist
            if not format_part or not imgstr:
                logger.warning(f"Invalid base64 data for {filename_suffix}, session {session.id}")
                return False
            
            # Validate MIME type (format is like "data:image/jpeg")
            mime_type = format_part.split(':')[1] if ':' in format_part else None
            if mime_type not in ALLOWED_MIME_TYPES:
                logger.warning(f"Invalid MIME type '{mime_type}' for {filename_suffix}, session {session.id}. Allowed: {ALLOWED_MIME_TYPES}")
                return False
            
            # Get file extension from MIME type
            ext = mime_type.split('/')[-1]
            if ext == 'jpeg':
                ext = 'jpg'
            
            if not ext:
                logger.warning(f"Invalid file extension for {filename_suffix}, session {session.id}")
                return False
            
            # Decode base64
            try:
                decoded_data = base64.b64decode(imgstr)
            except Exception as e:
                logger.error(f"Error decoding base64 for {filename_suffix}, session {session.id}: {e}", exc_info=True)
                return False
            
            # Check file size
            size_mb = len(decoded_data) / (1024 * 1024)
            if size_mb > MAX_SIZE_MB:
                logger.warning(f"File too large ({size_mb:.2f}MB > {MAX_SIZE_MB}MB) for {filename_suffix}, session {session.id}")
                return False
            
            # Validate image magic bytes (basic content validation)
            if not self._is_valid_image_header(decoded_data):
                logger.warning(f"Invalid image content (magic bytes check failed) for {filename_suffix}, session {session.id}")
                return False
            
            file_name = f"{session.id}_{filename_suffix}.{ext}"
            data = ContentFile(decoded_data, name=file_name)

            # Create and save SessionImage
            session_image = SessionImage.objects.create(
                session=session,
                category=category,
                image=data
            )
            
            logger.info(f"Successfully saved {filename_suffix} image: {session_image.id} ({size_mb:.2f}MB) for session {session.id}")
            return True
            
        except Exception as e:
            logger.error(f"Error saving image ({filename_suffix}) for session {session.id}: {e}", exc_info=True)
            return False

    def _is_valid_image_header(self, data):
        """
        Validate image by checking magic bytes (file signature).
        Prevents uploading non-image files disguised as images.
        """
        if len(data) < 8:
            return False
        
        # JPEG: starts with FF D8 FF
        if data[:3] == b'\xff\xd8\xff':
            return True
        
        # PNG: starts with 89 50 4E 47 0D 0A 1A 0A
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            return True
        
        # WebP: starts with RIFF....WEBP
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            return True
        
        return False
