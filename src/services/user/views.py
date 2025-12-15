import base64

from django.db import transaction
from django.shortcuts import render
from django.core.files.base import ContentFile
from django.http import JsonResponse
from .models import VerificationSession, SessionImage
from django.views import View
class UserDashboardView(View):
    template_name = "user/dashboard.html"

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name)



class VerifySessionView(View):
    def get_session(self, token):
        # We try to get the session. If not found or invalid, return None
        try:
            return VerificationSession.objects.get(id=token)
        except (VerificationSession.DoesNotExist, ValueError):
            return None

    def get(self, request, token):
        session = self.get_session(token)

        # 1. Invalid Session -> Error Page
        if not session or session.status in ['APPROVED', 'REJECTED']:
            return render(request, "user/session_error.html")

        # 2. Logic: Where is the user in the flow?
        progress = session.progress

        # A. Intro Not Seen -> Show Intro
        if not progress.get('intro_seen'):
            return render(request, "user/session_intro.html", {"session_token": token, "current_step": "intro"})

        # B. ID Not Uploaded -> Show Step 1
        if not progress.get('id_complete'):
            return render(request, "user/step_1_document.html", {"session_token": token, "current_step": "document"})

        # C. Face Not Uploaded -> Show Step 2
        if not progress.get('face_complete'):
            return render(request, "user/step_2_selfie.html", {"session_token": token, "current_step": "selfie"})

        # D. Everything Done -> Show Success (Re-using Step 2 template but forcing success view)
        # We can pass a context variable to force the success state immediately
        return render(request, "user/step_2_selfie.html", {
            "session_token": token,
            "force_success": True,
            "current_step": "complete"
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
                    # Save images first
                    if front_data:
                        if not self.save_base64_image(session, front_data, 'ID_CARD', 'front'):
                            return JsonResponse({"error": "Failed to save front image"}, status=400)
                    
                    if back_data:
                        if not self.save_base64_image(session, back_data, 'ID_CARD', 'back'):
                            return JsonResponse({"error": "Failed to save back image"}, status=400)

                    # 2. Only update Progress AFTER images are successfully saved
                    session.progress['id_complete'] = True
                    session.progress['document_type'] = doc_type
                    session.status = 'CAPTURING'
                    session.save()

            except Exception as e:
                print(f"Error processing document upload: {e}")
                return JsonResponse({"error": "Error processing upload"}, status=500)

            return JsonResponse({"status": "success"})

        # --- ACTION: UPLOAD SELFIE (Step 2) ---
        if step == 'selfie_upload':
            selfie_data = data.get('selfie_image')

            try:
                with transaction.atomic():
                    # Save image first
                    if selfie_data:
                        if not self.save_base64_image(session, selfie_data, 'FACE', 'selfie'):
                            return JsonResponse({"error": "Failed to save selfie image"}, status=400)
                    else:
                        return JsonResponse({"error": "No selfie image provided"}, status=400)

                    # 2. Only update Progress & Finalize AFTER image is successfully saved
                    session.progress['face_complete'] = True
                    session.status = 'COMPLETED_PENDING_MANUAL_VERIFICATION'
                    session.save()

                    # TRIGGER YOUR WEBHOOK/SIGNAL HERE LATER

            except Exception as e:
                print(f"Error processing selfie upload: {e}")
                return JsonResponse({"error": "Error processing upload"}, status=500)

            return JsonResponse({"status": "success"})

        return JsonResponse({"error": "Unknown step"}, status=400)

    def save_base64_image(self, session, base64_string, category, filename_suffix):
        """
        Helper to convert base64 to Django File and save.
        
        Returns:
            True if image was saved successfully, False otherwise
        """
        try:
            # Validate base64 string format
            if not base64_string or ';base64,' not in base64_string:
                print(f"Invalid base64 format for {filename_suffix}")
                return False

            format, imgstr = base64_string.split(';base64,')
            
            # Validate format
            if not format or not imgstr:
                print(f"Invalid base64 data for {filename_suffix}")
                return False
            
            ext = format.split('/')[-1]
            if not ext:
                print(f"Invalid file extension for {filename_suffix}")
                return False
            
            file_name = f"{session.id}_{filename_suffix}.{ext}"
            
            # Decode base64 and create ContentFile
            try:
                decoded_data = base64.b64decode(imgstr)
            except Exception as e:
                print(f"Error decoding base64 for {filename_suffix}: {e}")
                return False
            
            data = ContentFile(decoded_data, name=file_name)

            # Create and save SessionImage
            session_image = SessionImage.objects.create(
                session=session,
                category=category,
                image=data
            )
            
            print(f"Successfully saved {filename_suffix} image: {session_image.id}")
            return True
            
        except Exception as e:
            print(f"Error saving image ({filename_suffix}): {e}")
            return False
