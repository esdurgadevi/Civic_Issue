# api/urls.py

from django.urls import path
from . import views

urlpatterns = [
    # User routes
    path('users/register',                  views.RegisterView.as_view()),
    path('users/login',                     views.LoginView.as_view()),
    path('users/me',                        views.ProfileView.as_view()),
    path('users',                           views.UsersListView.as_view()),
    path('users/notifications/read',        views.MarkNotificationsReadView.as_view()),
    path('upload/photo',                    views.UploadPhotoView.as_view()),

    # Issue routes
    path('issues',                          views.IssueListCreateView.as_view()),
    path('issues/check-duplicate',          views.CheckDuplicateView.as_view()),
    path('issues/<int:pk>',                 views.IssueDetailView.as_view()),
    path('issues/<int:pk>/vote',            views.IssueVoteView.as_view()),
    path('issues/<int:pk>/comments',        views.IssueCommentView.as_view()),
    path('issues/<int:pk>/status',          views.IssueStatusView.as_view()),
    path('issues/<int:pk>/support',         views.IssueSupportView.as_view()),
    path('issues/<int:pk>/report',          views.IssueReportView.as_view()),

    # Authority routes
    path('authority/login',                 views.AuthorityLoginView.as_view()),
    path('authority/issues',               views.AuthorityIssuesView.as_view()),
    path('authority/issues/<int:pk>/status', views.AuthorityIssueStatusView.as_view()),
    path('authority/issues/<int:pk>',       views.AuthorityRemoveIssueView.as_view()),
    path('authority/stats',                 views.AuthorityStatsView.as_view()),
    path('analytics',                       views.AnalyticsView.as_view()),
]