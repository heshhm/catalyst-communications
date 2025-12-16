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
        recent_sessions = sessions.order_by('-created_at')[:5]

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


class PerformOCRView(LoginRequiredMixin, View):
    """Trigger OCR processing for ID card images in a session."""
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

        # Get ID card images
        id_card_images = session.images.filter(category='ID_CARD')

        if not id_card_images.exists():
            return JsonResponse({
                'success': False,
                'error': 'No ID card images found for this session.'
            }, status=400)

        # Perform OCR on each ID card image
        for image in id_card_images:
            if not image.ocr_performed:
                self._perform_ocr(image)

        return JsonResponse({
            'success': True,
            'message': 'OCR processing completed successfully.'
        })

    def _perform_ocr(self, image):
        """
        Perform OCR on a single image.
        This method will be implemented later with actual OCR logic.
        """
        # TODO: Implement actual OCR processing
        pass
