# api/views.py

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from django.core.files.storage import default_storage
from django.conf import settings

import json, os, bcrypt

from .models import User, Issue, Comment, Notification, Authority, IssueReport, IssueSupporter
from .serializers import UserSerializer, IssueSerializer, NotificationSerializer
from .utils import (detect_spam_content, check_for_duplicates,
                    extract_keywords, predict_issue_severity, calculate_distance)


# Helper to generate JWT tokens for a user
def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    # refresh['userId'] = user.id
    return str(refresh.access_token)


# ─── USER ROUTES ──────────────────────────────────────────────────────────────

class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        if User.objects.filter(email=data['email']).exists():
            return Response({'error': 'Email already registered'}, status=400)

        initials = ''.join([n[0] for n in data['name'].split()]).upper()
        avatar = f"https://placehold.co/150/e2e8f0/0f172a?text={initials}"

        user = User.objects.create_user(
            email=data['email'], name=data['name'],
            password=data['password'], phone=data['phone'],
            age=data['age'], sex=data['sex'],
            aadhaar=data['aadhaar'], address=data['address']
        )
        user.avatar = avatar
        user.save()

        Notification.objects.create(
            user=user,
            text='Welcome to CivicPulse! Help make your community better by reporting issues.'
        )

        token = get_tokens_for_user(user)
        return Response({
            'user': {'id': user.id, 'name': user.name, 'email': user.email, 'avatar': avatar, 'score': 0},
            'token': token
        }, status=201)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response({'error': 'Invalid credentials'}, status=400)

        if not user.check_password(password):
            return Response({'error': 'Invalid credentials'}, status=400)

        notifications = NotificationSerializer(
            user.notifications.order_by('-created_at'), many=True
        ).data

        token = get_tokens_for_user(user)
        user_data = UserSerializer(user).data
        user_data['notifications'] = notifications

        return Response({'user': user_data, 'token': token})


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        notifications = NotificationSerializer(
            user.notifications.order_by('-created_at'), many=True
        ).data
        data = UserSerializer(user).data
        data['notifications'] = notifications
        return Response(data)

    def put(self, request):
        user = request.user
        for field in ['name', 'phone', 'age', 'sex', 'address']:
            if field in request.data:
                setattr(user, field, request.data[field])
        user.save()
        return Response(UserSerializer(user).data)


class UsersListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        users = User.objects.all().order_by('-score')
        return Response(UserSerializer(users, many=True).data)


class MarkNotificationsReadView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request):
        request.user.notifications.update(read=True)
        return Response({'message': 'Notifications marked as read'})


# ─── UPLOAD ROUTES ────────────────────────────────────────────────────────────

class UploadPhotoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        photo = request.FILES.get('photo')
        if not photo:
            return Response({'error': 'No photo uploaded'}, status=400)
        path = default_storage.save(f'{photo.name}', photo)
        url = request.build_absolute_uri(settings.MEDIA_URL + photo.name)
        print(url)
        return Response({'success': True, 'photoUrl': url})


# ─── ISSUE ROUTES ─────────────────────────────────────────────────────────────

class IssueListCreateView(APIView):

    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsAuthenticated()]

    def get(self, request):
        issues = Issue.objects.exclude(status__in=['Spam', 'Removed']).order_by('-created_at')

        status_filter = request.query_params.get('status')
        category = request.query_params.get('category')

        if status_filter and status_filter != 'all':
            issues = issues.filter(status=status_filter)
        if category:
            issues = issues.filter(category=category)

        return Response(IssueSerializer(issues, many=True).data)

    def post(self, request):
        data = request.data
        title = data.get('title')
        description = data.get('description')
        category = data.get('category')
        location = data.get('location')
        coordinates = data.get('coordinates', {})
        lat = coordinates.get('lat')
        lng = coordinates.get('lng')
        photos = data.get('photos', [])
        image = data.get('image', '')

        # Severity prediction (calls predict_severity.py or fallback)
        severity_result = predict_issue_severity(title, description, category, lat, lng)

        # Spam detection
        spam_check = detect_spam_content(title, description, category)

        # Duplicate check (skip if critical)
        if not severity_result.get('is_critical'):
            dup = check_for_duplicates(title, category, lat, lng, description)
            if dup['isDuplicate']:
                return Response({
                    'error': 'Similar issue found nearby',
                    'duplicate': True,
                    'existingIssue': dup['existingIssue']
                }, status=409)

        keywords = extract_keywords(description, title, category)
        image_urls = photos if photos else ([image] if image else ['https://placehold.co/600x400'])

        issue = Issue.objects.create(
            reporter=request.user,
            title=title, category=category,
            location=location, description=description,
            image=image_urls[0], images=json.dumps(image_urls),
            lat=lat, lng=lng,
            intensity=coordinates.get('intensity', 10),
            spam_score=spam_check['spamScore'],
            is_spam=spam_check['isSpam'],
            keywords=json.dumps(keywords),
            severity=severity_result.get('severity', 1),
            is_critical=severity_result.get('is_critical', False),
            status='Spam' if spam_check['isSpam'] else 'Reported'
        )

        # Award points
        points = 100 if severity_result.get('is_critical') else (10 if spam_check['isSpam'] else 50)
        request.user.score += points
        request.user.save()

        # Notify authorities if critical
        if severity_result.get('is_critical'):
            for authority in Authority.objects.all():
                Notification.objects.create(
                    user=request.user,
                    text=f"CRITICAL ISSUE: {severity_result.get('reason')}",
                    is_critical=True
                )

        return Response(IssueSerializer(issue).data, status=201)


class IssueDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        try:
            issue = Issue.objects.get(pk=pk)
        except Issue.DoesNotExist:
            return Response({'error': 'Issue not found'}, status=404)
        return Response(IssueSerializer(issue).data)


class IssueVoteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            issue = Issue.objects.get(pk=pk)
        except Issue.DoesNotExist:
            return Response({'error': 'Issue not found'}, status=404)

        if issue.status in ['Spam', 'Removed']:
            return Response({'error': 'Cannot vote on this issue'}, status=400)

        vote_type = request.data.get('voteType', 'upvote')
        voted_by = json.loads(issue.voted_by or '[]')
        user_id = request.user.id

        existing = next((v for v in voted_by if v['userId'] == user_id), None)

        if existing is None:
            voted_by.append({'userId': user_id, 'type': vote_type})
            if vote_type == 'upvote':
                issue.upvotes += 1
                issue.intensity = min(50, issue.intensity + 5)
            else:
                issue.downvotes += 1
                issue.intensity = max(5, issue.intensity - 3)
        elif existing['type'] == vote_type:
            voted_by.remove(existing)
            if vote_type == 'upvote':
                issue.upvotes -= 1
            else:
                issue.downvotes -= 1
        else:
            existing['type'] = vote_type
            if vote_type == 'upvote':
                issue.upvotes += 1
                issue.downvotes -= 1
            else:
                issue.upvotes -= 1
                issue.downvotes += 1

        # Auto spam if too many downvotes
        if issue.downvotes >= 5 and issue.downvotes > issue.upvotes * 2:
            issue.status = 'Spam'

        issue.voted_by = json.dumps(voted_by)
        issue.save()
        return Response(IssueSerializer(issue).data)


class IssueCommentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        text = request.data.get('text', '')
        if len(text) < 3 or len(text) > 1000:
            return Response({'error': 'Comment must be between 3 and 1000 characters'}, status=400)

        issue = Issue.objects.get(pk=pk)
        Comment.objects.create(issue=issue, user=request.user, text=text)
        return Response(IssueSerializer(issue).data)


class IssueStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, pk):
        issue = Issue.objects.get(pk=pk)
        issue.status = request.data.get('status', issue.status)
        issue.save()

        Notification.objects.create(
            user=issue.reporter,
            text=f'Issue "{issue.title}" status updated to {issue.status}'
        )
        return Response(IssueSerializer(issue).data)


class IssueSupportView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        issue = Issue.objects.get(pk=pk)

        if IssueSupporter.objects.filter(issue=issue, user=request.user).exists():
            return Response({'error': 'You already support this issue'}, status=400)

        IssueSupporter.objects.create(issue=issue, user=request.user)
        issue.upvotes += 1
        issue.save()

        request.user.score += 25
        request.user.save()

        Notification.objects.create(
            user=issue.reporter,
            text=f'{request.user.name} supports your report: "{issue.title}"'
        )
        return Response(IssueSerializer(issue).data)


class IssueReportView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        issue = Issue.objects.get(pk=pk)

        if IssueReport.objects.filter(issue=issue, reporter=request.user).exists():
            return Response({'error': 'You already reported this issue'}, status=400)

        IssueReport.objects.create(
            issue=issue, reporter=request.user,
            reason=request.data.get('reason'),
            details=request.data.get('details')
        )

        if IssueReport.objects.filter(issue=issue).count() >= 3:
            issue.status = 'Spam'
            issue.save()

        return Response({'success': True})


class CheckDuplicateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data
        spam = detect_spam_content(data['title'], data['description'], data['category'])
        if spam['isSpam']:
            return Response({'error': 'Content appears to be spam'}, status=400)

        coords = data.get('coordinates', {})
        result = check_for_duplicates(
            data['title'], data['category'],
            coords.get('lat'), coords.get('lng'),
            data['description']
        )
        return Response(result)


# ─── AUTHORITY ROUTES ─────────────────────────────────────────────────────────

class AuthorityLoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        official_id = request.data.get('officialId')
        password = request.data.get('password')

        try:
            authority = Authority.objects.get(official_id=official_id)
        except Authority.DoesNotExist:
            return Response({'error': 'Invalid credentials'}, status=400)

        if not bcrypt.checkpw(password.encode(), authority.password.encode()):
            return Response({'error': 'Invalid credentials'}, status=400)

        token_obj = AccessToken()
        token_obj['user_id'] = authority.id
        token_obj['role'] = 'authority'
        token = str(token_obj)

        return Response({'authority': {'id': authority.id, 'name': authority.name}, 'token': token})
from rest_framework_simplejwt.tokens import AccessToken as JWTAccessToken
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

class AuthorityAuthentication(BaseAuthentication):
    def authenticate(self, request):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return None
        token_str = auth_header.split(' ')[1]
        try:
            token = JWTAccessToken(token_str)
            if token.get('role') != 'authority':
                raise AuthenticationFailed('Not an authority token')
            authority = Authority.objects.get(id=token['user_id'])
            return (authority, token)
        except Exception:
            raise AuthenticationFailed('Invalid authority token')
        
class AuthorityIssuesView(APIView):
    authentication_classes = [AuthorityAuthentication]  # ← add this

    def get(self, request):
        issues = Issue.objects.all().order_by('-created_at')
        return Response(IssueSerializer(issues, many=True).data)


class AuthorityIssueStatusView(APIView):
    authentication_classes = [AuthorityAuthentication]  # ← add this

    def put(self, request, pk):
        issues = Issue.objects.all().order_by('-created_at')
        return Response(IssueSerializer(issues, many=True).data)
        # ... same code as before


class AuthorityRemoveIssueView(APIView):
    authentication_classes = [AuthorityAuthentication]  # ← add this

    def delete(self, request, pk):
        issues = Issue.objects.all().order_by('-created_at')
        return Response(IssueSerializer(issues, many=True).data)

        # ... same code as before


class AuthorityStatsView(APIView):
    authentication_classes = [AuthorityAuthentication]  # ← add this

    def get(self, request):
        issues = Issue.objects.all().order_by('-created_at')
        return Response(IssueSerializer(issues, many=True).data)

        # ... same code as before

class AnalyticsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        from django.db.models import Count
        by_category = list(
            Issue.objects.exclude(status__in=['Spam','Removed'])
            .values('category').annotate(count=Count('id'))
        )
        return Response({
            'stats': {
                'totalIssues': Issue.objects.exclude(status__in=['Spam','Removed']).count(),
                'spamIssues': Issue.objects.filter(status='Spam').count(),
                'resolved': Issue.objects.filter(status='Resolved').count(),
                'inProgress': Issue.objects.filter(status='In Progress').count(),
            },
            'byCategory': by_category
        })