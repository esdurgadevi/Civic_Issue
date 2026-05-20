# api/models.py
# These replace all the CREATE TABLE statements in your server.js

from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
import json


# ─── USER ────────────────────────────────────────────────────────────────────

class UserManager(BaseUserManager):
    def create_user(self, email, name, password, phone, age, sex, aadhaar, address):
        user = self.model(
            email=email, name=name, phone=phone,
            age=age, sex=sex, aadhaar=aadhaar, address=address
        )
        user.set_password(password)  # hashes password like bcrypt
        user.save()
        return user


class User(AbstractBaseUser):
    SEX_CHOICES = [('Male', 'Male'), ('Female', 'Female'), ('Other', 'Other')]

    name        = models.CharField(max_length=255)
    email       = models.EmailField(unique=True)
    phone       = models.CharField(max_length=20)
    age         = models.IntegerField()
    sex         = models.CharField(max_length=10, choices=SEX_CHOICES)
    aadhaar     = models.CharField(max_length=20)
    address     = models.TextField()
    avatar      = models.TextField(blank=True, null=True)
    score       = models.IntegerField(default=0)
    badges      = models.TextField(default='[]')   # stored as JSON string
    spam_reports= models.IntegerField(default=0)
    is_verified = models.BooleanField(default=False)
    created_at  = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    objects = UserManager()

    def get_badges(self):
        return json.loads(self.badges)


# ─── AUTHORITY ───────────────────────────────────────────────────────────────

class Authority(models.Model):
    official_id = models.CharField(max_length=100, unique=True)
    name        = models.CharField(max_length=255)
    password    = models.CharField(max_length=255)  # hashed
    department  = models.CharField(max_length=255)
    role        = models.CharField(max_length=50, default='authority')
    created_at  = models.DateTimeField(auto_now_add=True)


# ─── ISSUE ───────────────────────────────────────────────────────────────────

class Issue(models.Model):
    STATUS_CHOICES = [
        ('Reported', 'Reported'),
        ('In Progress', 'In Progress'),
        ('Resolved', 'Resolved'),
        ('Spam', 'Spam'),
        ('Removed', 'Removed'),
    ]

    reporter    = models.ForeignKey(User, on_delete=models.CASCADE, related_name='issues')
    title       = models.CharField(max_length=500)
    category    = models.CharField(max_length=100)
    location    = models.TextField()
    status      = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Reported')
    upvotes     = models.IntegerField(default=0)
    downvotes   = models.IntegerField(default=0)
    voted_by    = models.TextField(default='[]')   # JSON
    image       = models.TextField(blank=True, null=True)
    images      = models.TextField(default='[]')   # JSON
    description = models.TextField()
    lat         = models.FloatField(null=True, blank=True)
    lng         = models.FloatField(null=True, blank=True)
    intensity   = models.IntegerField(default=10)
    duplicate_of= models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL)
    is_merged   = models.BooleanField(default=False)
    spam_score  = models.FloatField(default=0)
    is_spam     = models.BooleanField(default=False)
    keywords    = models.TextField(default='[]')   # JSON
    severity    = models.IntegerField(default=1)
    is_critical = models.BooleanField(default=False)
    created_at  = models.DateTimeField(auto_now_add=True)

    def get_images(self):
        return json.loads(self.images)

    def get_keywords(self):
        return json.loads(self.keywords)

    def get_voted_by(self):
        return json.loads(self.voted_by)


# ─── COMMENT ─────────────────────────────────────────────────────────────────

class Comment(models.Model):
    issue      = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name='comments')
    user       = models.ForeignKey(User, on_delete=models.CASCADE)
    text       = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


# ─── NOTIFICATION ─────────────────────────────────────────────────────────────

class Notification(models.Model):
    user       = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    text       = models.TextField()
    read       = models.BooleanField(default=False)
    is_critical= models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


# ─── ISSUE REPORT ─────────────────────────────────────────────────────────────

class IssueReport(models.Model):
    issue      = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name='reports')
    reporter   = models.ForeignKey(User, on_delete=models.CASCADE)
    reason     = models.TextField()
    details    = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('issue', 'reporter')


# ─── ISSUE SUPPORTER ──────────────────────────────────────────────────────────

class IssueSupporter(models.Model):
    issue      = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name='supporters')
    user       = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('issue', 'user')