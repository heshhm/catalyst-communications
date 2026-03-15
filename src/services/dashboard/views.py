from django.shortcuts import render, get_object_or_404, redirect
from django.views import View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.utils import timezone
from django.db import transaction
from django.views.decorators.http import require_POST
from django.utils.decorators import method_decorator
from django.db.models import Count, Q
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger

from src.services.user.models import VerificationSession, SessionImage, ClientApp
from src.services.dashboard.models import VerificationReview

import json
import requests
import random
from django.conf import settings


class LoginView(View):
    """Simple login view for dashboard access."""
    template_name = "auth/login.html"

    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('user_dashboard')
        return render(request, self.template_name)

    def post(self, request, *args, **kwargs):
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        remember = request.POST.get('remember', False)

        if not username or not password:
            messages.error(request, 'Please enter both username and password.')
            return render(request, self.template_name)

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            if not remember:
                request.session.set_expiry(0)
            next_url = request.GET.get('next', 'user_dashboard')
            return redirect(next_url)
        else:
            messages.error(request, 'Invalid username or password.')
            return render(request, self.template_name, {'username': username})


class LogoutView(View):
    """Simple logout view."""

    def get(self, request, *args, **kwargs):
        logout(request)
        messages.success(request, 'You have been logged out successfully.')
        return redirect('login')

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class UserDashboardView(LoginRequiredMixin, View):
    """Main dashboard with overview statistics."""
    template_name = "dashboard/dashboard.html"
    login_url = '/auth/login/'

    def get(self, request, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            messages.error(request, "You don't have a client application set up.")
            return redirect('login')

        # Get statistics for this client's sessions
        sessions = VerificationSession.objects.filter(client=client_app)

        stats = {
            'total_sessions': sessions.count(),
            'pending_review': sessions.filter(status='COMPLETED_PENDING_MANUAL_VERIFICATION').count(),
            'approved': sessions.filter(status='APPROVED').count(),
            'rejected': sessions.filter(status='REJECTED').count(),
            'in_progress': sessions.filter(status__in=['INITIATED', 'CAPTURING']).count(),
        }

        # Recent sessions (last 5)
        recent_sessions = sessions.order_by('-created_at')[:8]

        context = {
            'stats': stats,
            'recent_sessions': recent_sessions,
        }
        return render(request, self.template_name, context)


class VerificationQueueView(LoginRequiredMixin, View):
    """List of sessions pending manual verification."""
    template_name = "dashboard/verification_queue.html"
    login_url = '/auth/login/'

    def get(self, request, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            messages.error(request, "You don't have a client application set up.")
            return redirect('login')

        # Filter parameters
        status_filter = request.GET.get('status', 'pending')
        search_query = request.GET.get('search', '')

        # Base queryset
        sessions = VerificationSession.objects.filter(client=client_app)

        # Apply filters
        if status_filter == 'pending':
            sessions = sessions.filter(status='COMPLETED_PENDING_MANUAL_VERIFICATION')
        elif status_filter == 'approved':
            sessions = sessions.filter(status='APPROVED')
        elif status_filter == 'rejected':
            sessions = sessions.filter(status='REJECTED')
        elif status_filter == 'all':
            pass  # No filter

        # Search by user_uuid
        if search_query:
            sessions = sessions.filter(user_uuid__icontains=search_query)

        # Annotate with image counts
        sessions = sessions.annotate(
            face_count=Count('images', filter=Q(images__category='FACE')),
            id_card_count=Count('images', filter=Q(images__category='ID_CARD'))
        ).order_by('-created_at')

        # Create reviews for pending sessions that don't have one
        for session in sessions.filter(status='COMPLETED_PENDING_MANUAL_VERIFICATION'):
            VerificationReview.objects.get_or_create(session=session)

        # Pagination
        paginator = Paginator(sessions, 20)
        page = request.GET.get('page')
        try:
            sessions_page = paginator.page(page)
        except PageNotAnInteger:
            sessions_page = paginator.page(1)
        except EmptyPage:
            sessions_page = paginator.page(paginator.num_pages)

        context = {
            'sessions': sessions_page,
            'status_filter': status_filter,
            'search_query': search_query,
        }
        return render(request, self.template_name, context)


class SessionDetailView(LoginRequiredMixin, View):
    """Detailed view of a session for manual verification."""
    template_name = "dashboard/session_detail.html"
    login_url = '/auth/login/'

    def get(self, request, session_id, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            messages.error(request, "You don't have a client application set up.")
            return redirect('login')

        session = get_object_or_404(
            VerificationSession,
            id=session_id,
            client=client_app
        )

        # Get or create review
        review, created = VerificationReview.objects.get_or_create(session=session)

        if created or review.status == 'PENDING':
            # Mark review as in progress
            review.status = 'IN_PROGRESS'
            review.reviewer = request.user
            review.started_at = timezone.now()
            review.save()

        # Group images by category
        face_images = list(session.images.filter(category='FACE').order_by('created_at'))
        id_card_images = list(session.images.filter(category='ID_CARD').order_by('created_at'))

        # Get rejection reasons for dropdown
        rejection_reasons = VerificationReview.REJECTION_REASONS

        # Get raw ID card images for OCR section (front and back)
        id_card_front = session.images.filter(category='ID_CARD').order_by('created_at').first()
        id_card_back = session.images.filter(category='ID_CARD').order_by('created_at').last()
        
        # Check if both cards are the same (only one image uploaded)
        if id_card_front and id_card_back and id_card_front.id == id_card_back.id:
            id_card_back = None

        # Check if session is complete (all required steps done)
        progress = session.progress or {}
        session_complete = all([
            progress.get('intro_seen'),
            progress.get('id_complete'),
            progress.get('face_complete')
        ])

        context = {
            'session': session,
            'review': review,
            'face_images': face_images,
            'id_card_images': id_card_images,
            'rejection_reasons': rejection_reasons,
            'id_card_front': id_card_front,
            'id_card_back': id_card_back,
            'session_complete': session_complete,
        }
        return render(request, self.template_name, context)


class CompleteReviewView(LoginRequiredMixin, View):
    """Complete the review and update session status."""
    login_url = '/auth/login/'

    def post(self, request, session_id, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'No client app'}, status=403)

        session = get_object_or_404(
            VerificationSession,
            id=session_id,
            client=client_app
        )

        review = get_object_or_404(VerificationReview, session=session)

        action = request.POST.get('decision')  # 'approve' or 'reject'
        notes = request.POST.get('admin_notes', '')
        rejection_code = request.POST.get('rejection_code', '')

        # Check if session is complete (all required steps done)
        progress = session.progress or {}
        if not (progress.get('intro_seen') and progress.get('id_complete') and progress.get('face_complete')):
            messages.error(request, 'Session incomplete. User has not finished all verification steps.')
            return redirect('session_detail', session_id=session_id)

        # Validate action before transaction
        if action not in ['approve', 'reject']:
            messages.error(request, 'Invalid action. Please select Approve or Reject.')
            return redirect('session_detail', session_id=session_id)

        # Validate rejection_code is provided when rejecting
        if action == 'reject' and not rejection_code:
            messages.error(request, 'Please select a rejection reason.')
            return redirect('session_detail', session_id=session_id)

        with transaction.atomic():
            review.notes = notes
            review.rejection_code = rejection_code if action == 'reject' else ''
            review.completed_at = timezone.now()
            review.status = 'COMPLETED'
            review.save()

            if action == 'approve':
                session.status = 'APPROVED'
            elif action == 'reject':
                session.status = 'REJECTED'

            session.save()

        # TODO: Trigger webhook to notify client's backend

        messages.success(request, f'Session {action}d successfully!')
        return redirect('session_detail', session_id=session_id)


class ApplicantsListView(LoginRequiredMixin, View):
    """List all applicants/sessions."""
    template_name = "dashboard/applicants_list.html"
    login_url = '/auth/login/'

    def get(self, request, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            messages.error(request, "You don't have a client application set up.")
            return redirect('login')

        # Search parameter
        search_query = request.GET.get('search', '')

        # Get all sessions
        sessions = VerificationSession.objects.filter(
            client=client_app
        )

        # Apply search filter
        if search_query:
            sessions = sessions.filter(user_uuid__icontains=search_query)

        sessions = sessions.annotate(
            face_count=Count('images', filter=Q(images__category='FACE')),
            id_card_count=Count('images', filter=Q(images__category='ID_CARD'))
        ).order_by('-created_at')

        # Pagination
        paginator = Paginator(sessions, 20)
        page = request.GET.get('page')
        try:
            sessions_page = paginator.page(page)
        except PageNotAnInteger:
            sessions_page = paginator.page(1)
        except EmptyPage:
            sessions_page = paginator.page(paginator.num_pages)

        context = {
            'sessions': sessions_page,
            'search_query': search_query,
        }
        return render(request, self.template_name, context)


class IncompleteSessionsView(LoginRequiredMixin, View):
    """List sessions that are incomplete (INITIATED or CAPTURING)."""
    template_name = "dashboard/incomplete_sessions.html"
    login_url = '/auth/login/'

    def get(self, request, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            messages.error(request, "You don't have a client application set up.")
            return redirect('login')

        # Get incomplete sessions (INITIATED or CAPTURING)
        sessions = VerificationSession.objects.filter(
            client=client_app,
            status__in=['INITIATED', 'CAPTURING']
        ).annotate(
            face_count=Count('images', filter=Q(images__category='FACE')),
            id_card_count=Count('images', filter=Q(images__category='ID_CARD'))
        ).order_by('-created_at')

        # Pagination
        paginator = Paginator(sessions, 20)
        page = request.GET.get('page')
        try:
            sessions_page = paginator.page(page)
        except PageNotAnInteger:
            sessions_page = paginator.page(1)
        except EmptyPage:
            sessions_page = paginator.page(paginator.num_pages)

        context = {
            'sessions': sessions_page,
        }
        return render(request, self.template_name, context)


class DeleteSessionView(LoginRequiredMixin, View):
    """Delete a verification session (POST only)."""
    login_url = '/auth/login/'

    @method_decorator(require_POST)
    def post(self, request, session_id, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'No client app'}, status=403)

        session = get_object_or_404(
            VerificationSession,
            id=session_id,
            client=client_app
        )

        # Delete the session and return JSON for the UI to handle
        session.delete()
        return JsonResponse({'success': True})


# ----------------------------- OCR VIEW -----------------------------
import easyocr
import json
from PIL import Image
import numpy as np
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views import View
from django.utils import timezone
from src.services.user.models import VerificationSession, SessionImage


class PerformOCRView(LoginRequiredMixin, View):
    login_url = '/auth/login/'

    def post(self, request, session_id, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except AttributeError:  # Handle case where user has no client_app
            return JsonResponse({'success': False, 'error': 'No client app'}, status=403)

        session = get_object_or_404(
            VerificationSession,
            id=session_id,
            client=client_app
        )

        # Get all ID card images
        id_card_images = session.images.filter(category='ID_CARD')

        if not id_card_images.exists():
            return JsonResponse({
                'success': False,
                'error': 'No ID card images found for this session.'
            }, status=400)

        # Initialize EasyOCR reader (supports French)
        # Note: Loading this per request is heavy. In production, consider a worker or global instance.
        reader = easyocr.Reader(['fr'], gpu=False)

        processed_count = 0
        results_summary = []

        for image_obj in id_card_images:
            if not image_obj.ocr_performed:
                try:
                    # Perform the smart OCR
                    extracted = self._perform_ocr(reader, image_obj)
                    
                    # Save results to DB
                    image_obj.ocr_data = extracted
                    image_obj.ocr_performed = True
                    image_obj.save()
                    
                    processed_count += 1
                    results_summary.append({
                        'image_id': image_obj.id,
                        'side': extracted.get('card_side', 'UNKNOWN'),
                        'data': extracted
                    })
                except Exception as e:
                    print(f"OCR error on image {image_obj.id}: {e}")

        if processed_count == 0:
            return JsonResponse({
                'success': False,
                'error': 'All images already processed or failed.'
            })

        return JsonResponse({
            'success': True,
            'message': f'OCR processing completed for {processed_count} image(s).',
            'results': results_summary
        })

    def _perform_ocr(self, reader, image_obj):
        """
        Reads image, detects front vs back, and routes to the correct parser.
        """
        img_path = image_obj.image.path
        img = Image.open(img_path).convert('RGB')
        img_np = np.array(img)

        # 1. Get raw results with bounding boxes
        # detail=1 gives us coordinates: [ ([[x,y]...], text, conf), ... ]
        results = reader.readtext(img_np, detail=1)

        # 2. Check for MRZ (Machine Readable Zone) to detect Back Side
        # Look for lines containing "<<" or starting with "IDFRA"
        mrz_lines = []
        for bbox, text, conf in results:
            clean_text = text.replace(" ", "").upper()
            if "<<" in clean_text or clean_text.startswith("IDFRA"):
                mrz_lines.append((bbox, clean_text))

        # If we found at least 2 lines that look like MRZ, treat as Back Side
        if len(mrz_lines) >= 2:
            return self._parse_mrz(mrz_lines)
        
        # 3. Otherwise, treat as Front Side (Spatial Search)
        return self._parse_front_spatial(results)

    def _parse_front_spatial(self, results):
        """
        Logic for Front Side: Uses spatial coordinates to find values below labels.
        """
        structured_data = {'card_side': 'FRONT'}
        
        # Configuration: Label keywords and where to look for the value
        fields_config = [
            {'key': 'surname',      'keywords': ['surname', 'nom /', 'nom'], 'search_pos': 'below'},
            {'key': 'given_names',  'keywords': ['given names', 'prénoms'],   'search_pos': 'below'},
            {'key': 'birth_date',   'keywords': ['date of birth', 'naiss'],   'search_pos': 'below'},
            {'key': 'birth_place',  'keywords': ['place of birth', 'lieu'],   'search_pos': 'below'},
            {'key': 'expiry_date',  'keywords': ['expiry', 'expir'],          'search_pos': 'below'},
            {'key': 'id_number',    'keywords': ['document no', 'document'],  'search_pos': 'below'},
            {'key': 'nationality',  'keywords': ['nationalité', 'nationality'],'search_pos': 'below'},
            {'key': 'sex',          'keywords': ['sexe', 'sex'],              'search_pos': 'below'},
        ]

        for field in fields_config:
            value = self._find_value_by_label(results, field['keywords'], field['search_pos'])
            if value:
                structured_data[field['key']] = value

        # Cleanup: Store raw text and average confidence
        all_text = [res[1] for res in results]
        structured_data["raw_text"] = " ".join(all_text)
        confs = [res[2] for res in results]
        structured_data["confidence"] = float(np.mean(confs)) if confs else 0.0
        
        return structured_data

    def _find_value_by_label(self, results, label_keywords, search_pos='below'):
        """
        Helper: Finds text blocks spatially close to a specific label.
        """
        # 1. Find the Label Box
        label_box = None
        label_text = ""
        
        for bbox, text, conf in results:
            lower_text = text.lower()
            if any(kw in lower_text for kw in label_keywords):
                label_box = bbox
                label_text = text
                break
        
        if not label_box:
            return None

        # Calculate Label Geometry
        l_x1, l_y1 = label_box[0]
        l_x3, l_y3 = label_box[2]
        l_cy = (l_y1 + l_y3) / 2
        l_cx = (l_x1 + l_x3) / 2
        l_height = abs(l_y3 - l_y1)

        best_candidate = None
        min_dist = float('inf')

        # 2. Search for the Value Box relative to Label
        for bbox, text, conf in results:
            if text == label_text: 
                continue

            v_x1, v_y1 = bbox[0]
            v_x3, v_y3 = bbox[2]
            v_cy = (v_y1 + v_y3) / 2
            v_cx = (v_x1 + v_x3) / 2
            
            # Logic for "BELOW"
            if search_pos == 'below':
                # Must be physically below the label
                if v_cy > l_cy + (l_height * 0.5):
                    # Must be roughly aligned horizontally
                    if abs(v_cx - l_cx) < 200: # Pixel tolerance
                        dist = v_cy - l_cy
                        # Must be close (within 4x label height)
                        if dist < min_dist and dist < (l_height * 4): 
                            min_dist = dist
                            best_candidate = text

        return best_candidate

    def _parse_mrz(self, mrz_lines):
        """
        Logic for Back Side: Parses the 3 lines of Machine Readable Zone code.
        """
        structured_data = {'card_side': 'BACK'}

        # Sort lines by vertical position (Y coordinate) to ensure Top -> Bottom order
        mrz_lines.sort(key=lambda x: x[0][0][1])
        
        lines = [text for _, text in mrz_lines]

        if not lines:
            return {'error': 'Failed to parse MRZ lines'}

        # Parsing logic for standard French CNIe (3 lines)
        try:
            # LINE 1: IDFRA...
            if len(lines) >= 1:
                l1 = lines[0]
                # ID Number is usually char 5 to 14
                if len(l1) > 14:
                    structured_data['id_number'] = l1[5:14]

            # LINE 2: 900713... (DOB, Sex, Expiry)
            if len(lines) >= 2:
                l2 = lines[1]
                
                # DOB: YYMMDD (Chars 0-6)
                if len(l2) >= 6 and l2[0:6].isdigit():
                    yy, mm, dd = l2[0:2], l2[2:4], l2[4:6]
                    # Simple century guess: if > 30 assume 19xx, else 20xx
                    prefix = "19" if int(yy) > 30 else "20"
                    structured_data['birth_date'] = f"{prefix}{yy}-{mm}-{dd}"
                
                # Sex: Char 7 (M/F)
                if len(l2) > 7:
                    structured_data['sex'] = l2[7]

                # Expiry: YYMMDD (Chars 8-14)
                if len(l2) >= 14 and l2[8:14].isdigit():
                    yy, mm, dd = l2[8:10], l2[10:12], l2[12:14]
                    structured_data['expiry_date'] = f"20{yy}-{mm}-{dd}"
            
            # LINE 3: Names
            if len(lines) >= 3:
                l3 = lines[2]
                parts = l3.split('<<')
                if len(parts) >= 1:
                    structured_data['surname'] = parts[0].replace('<', ' ').strip()
                if len(parts) >= 2:
                    structured_data['given_names'] = parts[1].replace('<', ' ').strip()

        except Exception as e:
            structured_data['mrz_error'] = str(e)

        structured_data['raw_mrz'] = "\n".join(lines)
        return structured_data
    

class TestCreateSessionLink(LoginRequiredMixin, View):

    def get(self, request, *args, **kwargs):
        BASE_URL = settings.BASE_URL
        ENDPOINT = "/api/v1/user/initiate-verification/"
        API_KEY = "sk_test_53D9XHvPydO95i4i7s3d3cETgiEE5AwwQ0QV0S6-wG8"
        USER_UUID = random.randint(9999, 99999)

        url = f"{BASE_URL}{ENDPOINT}"

        headers = {
            "X-API-KEY": API_KEY,
            "Content-Type": "application/json",
        }

        payload = {
            "user_uuid": USER_UUID
        }

        response = requests.post(url, headers=headers, json=payload, timeout=10)

        if response.status_code in (200, 201):
            res_data = response.json()
            print(res_data)
            verification_url = res_data.get('data', {}).get('verification_url', '')
            # Replace local BASE_URL with the ngrok public URL
            ngrok_domain = "https://nonabstemiously-stocky-cynthia.ngrok-free.dev"
            verification_url = verification_url.replace(settings.BASE_URL, ngrok_domain)
            return JsonResponse({"url": verification_url})

        return JsonResponse({"error": "failed", "details": response.text}, status=400)