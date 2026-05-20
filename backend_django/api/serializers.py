# api/serializers.py
# Serializers convert DB objects to JSON (like how server.js formatted responses)

from rest_framework import serializers
from .models import User, Issue, Comment, Notification, Authority
import json


class UserSerializer(serializers.ModelSerializer):
    badges = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'name', 'email', 'phone', 'age', 'sex',
                  'address', 'avatar', 'score', 'badges', 'created_at']

    def get_badges(self, obj):
        return json.loads(obj.badges or '[]')


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'text', 'read', 'is_critical', 'created_at']


class CommentSerializer(serializers.ModelSerializer):
    userId = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ['userId', 'text', 'created_at']

    def get_userId(self, obj):
        return {'_id': obj.user.id, 'name': obj.user.name, 'avatar': obj.user.avatar}


class IssueSerializer(serializers.ModelSerializer):
    reporterId  = serializers.SerializerMethodField()
    comments    = serializers.SerializerMethodField()
    images      = serializers.SerializerMethodField()
    keywords    = serializers.SerializerMethodField()
    voted_by    = serializers.SerializerMethodField()
    coordinates = serializers.SerializerMethodField()

    class Meta:
        model = Issue
        fields = [
            'id', 'title', 'category', 'location', 'status',
            'upvotes', 'downvotes', 'voted_by', 'image', 'images',
            'description', 'lat', 'lng', 'intensity', 'spam_score',
            'is_spam', 'keywords', 'severity', 'is_critical',
            'created_at', 'reporterId', 'comments', 'coordinates'
        ]

    def get_reporterId(self, obj):
        return {'id': obj.reporter.id, 'name': obj.reporter.name, 'avatar': obj.reporter.avatar}

    def get_comments(self, obj):
        return CommentSerializer(obj.comments.all().order_by('created_at'), many=True).data

    def get_images(self, obj):
        return json.loads(obj.images or '[]')

    def get_keywords(self, obj):
        return json.loads(obj.keywords or '[]')

    def get_voted_by(self, obj):
        return json.loads(obj.voted_by or '[]')

    def get_coordinates(self, obj):
        return {'lat': obj.lat, 'lng': obj.lng, 'intensity': obj.intensity}