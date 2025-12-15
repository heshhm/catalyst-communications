from django.shortcuts import render, get_object_or_404, redirect
from django.views import View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.http import JsonResponse
from django.utils import timezone
from django.db import transaction
from django.views.decorators.http import require_POST
from django.utils.decorators import method_decorator
from django.db.models import Count, Q

from src.services.user.models import VerificationSession, SessionImage, ClientApp
from src.services.dashboard.models import VerificationReview, ImageVerification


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
            review, created = VerificationReview.objects.get_or_create(session=session)
            if created:
                # Create image verification entries for each image
                for image in session.images.all():
                    ImageVerification.objects.get_or_create(
                        review=review,
                        image=image
                    )

        context = {
            'sessions': sessions,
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

            # Create image verification entries if needed
            for image in session.images.all():
                ImageVerification.objects.get_or_create(
                    review=review,
                    image=image
                )

        # Group images by category
        face_images = []
        id_card_images = []

        for img_verification in review.image_verifications.select_related('image').all():
            if img_verification.image.category == 'FACE':
                face_images.append(img_verification)
            else:
                id_card_images.append(img_verification)

        # Get rejection reasons for dropdown
        rejection_reasons = ImageVerification.REJECTION_REASONS

        context = {
            'session': session,
            'review': review,
            'face_images': face_images,
            'id_card_images': id_card_images,
            'rejection_reasons': rejection_reasons,
        }
        return render(request, self.template_name, context)


class VerifyImageView(LoginRequiredMixin, View):
    """API endpoint to verify/reject individual images."""
    login_url = '/auth/login/'

    def post(self, request, verification_id, *args, **kwargs):
        try:
            client_app = request.user.client_app
        except ClientApp.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'No client app'}, status=403)

        image_verification = get_object_or_404(
            ImageVerification,
            id=verification_id,
            review__session__client=client_app
        )

        action = request.POST.get('action')
        rejection_reason = request.POST.get('rejection_reason', '')
        rejection_notes = request.POST.get('rejection_notes', '')

        if action == 'approve':
            image_verification.status = 'APPROVED'
            image_verification.rejection_reason = None
            image_verification.rejection_notes = None
        elif action == 'reject':
            image_verification.status = 'REJECTED'
            image_verification.rejection_reason = rejection_reason
            image_verification.rejection_notes = rejection_notes
        else:
            return JsonResponse({'success': False, 'error': 'Invalid action'}, status=400)

        image_verification.verified_by = request.user
        image_verification.verified_at = timezone.now()
        image_verification.save()

        return JsonResponse({
            'success': True,
            'status': image_verification.status,
            'image_id': image_verification.id
        })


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

        action = request.POST.get('action')
        notes = request.POST.get('notes', '')

        # Check if all images have been reviewed
        pending_images = review.image_verifications.filter(status='PENDING').count()

        if pending_images > 0 and action == 'approve':
            return JsonResponse({
                'success': False,
                'error': f'{pending_images} image(s) still pending verification'
            }, status=400)

        # Check if any images were rejected
        rejected_images = review.image_verifications.filter(status='REJECTED').count()

        with transaction.atomic():
            review.notes = notes
            review.completed_at = timezone.now()
            review.status = 'COMPLETED'
            review.save()

            if action == 'approve':
                if rejected_images > 0:
                    return JsonResponse({
                        'success': False,
                        'error': f'{rejected_images} image(s) were rejected. Cannot approve session.'
                    }, status=400)
                session.status = 'APPROVED'
            elif action == 'reject':
                session.status = 'REJECTED'
            else:
                return JsonResponse({'success': False, 'error': 'Invalid action'}, status=400)

            session.save()

        # TODO: Trigger webhook to notify client's backend

        messages.success(request, f'Session {action}d successfully!')
        return JsonResponse({
            'success': True,
            'redirect_url': '/dashboard/queue/'
        })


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

        # Get all sessions
        sessions = VerificationSession.objects.filter(
            client=client_app
        ).annotate(
            face_count=Count('images', filter=Q(images__category='FACE')),
            id_card_count=Count('images', filter=Q(images__category='ID_CARD'))
        ).order_by('-created_at')

        context = {
            'sessions': sessions,
        }
        return render(request, self.template_name, context)

