import base64
from django.shortcuts import render
from django.core.files.base import ContentFile
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from .models import VerificationSession, SessionImage
from django.views import View
class UserDashboardView(View):
    template_name = "user/dashboard.html"

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name)



@method_decorator(csrf_exempt, name='dispatch')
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

            if front_data:
                self.save_base64_image(session, front_data, 'ID_CARD', 'front')
            if back_data:
                self.save_base64_image(session, back_data, 'ID_CARD', 'back')

            # 2. Update Progress
            session.progress['id_complete'] = True
            session.progress['document_type'] = doc_type
            session.status = 'CAPTURING'
            session.save()

            return JsonResponse({"status": "success"})

        # --- ACTION: UPLOAD SELFIE (Step 2) ---
        if step == 'selfie_upload':
            selfie_data = data.get('selfie_image')

            if selfie_data:
                self.save_base64_image(session, selfie_data, 'FACE', 'selfie')

            # 2. Update Progress & Finalize
            session.progress['face_complete'] = True
            session.status = 'COMPLETED_PENDING_MANUAL_VERIFICATION'
            session.save()

            # TRIGGER YOUR WEBHOOK/SIGNAL HERE LATER

            return JsonResponse({"status": "success"})

        return JsonResponse({"error": "Unknown step"}, status=400)

    def save_base64_image(self, session, base64_string, category, filename_suffix):
        """Helper to convert base64 to Django File and save."""
        try:
            format, imgstr = base64_string.split(';base64,')
            ext = format.split('/')[-1]
            file_name = f"{session.id}_{filename_suffix}.{ext}"
            data = ContentFile(base64.b64decode(imgstr), name=file_name)

            SessionImage.objects.create(
                session=session,
                category=category,
                image=data
            )
        except Exception as e:
            print(f"Error saving image: {e}")
