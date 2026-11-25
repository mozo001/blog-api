from django.db import models
from uuid import uuid4
from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser

# Create your models here.

class User(AbstractBaseUser):
    class Role(models.TextChoices):
        READER = 'reader', 'Reader'
        AUTHOR = 'author', 'Author'
        MODERATOR = 'moderator', 'Moderator'
        ADMIN = 'admin', 'Admin'
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.READER)
    is_blocked = models.BooleanField(default=False)

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    def block(self):
        self.is_blocked = True
        self.is_active = False
        self.save(update_fields=["is_blocked","is_active"])

    def unblock(self):
            self.is_blocked = False
            self.is_active = True
            self.save(update_fields=["is_blocked","is_active"])


    def __str__(self):
         return f"{self.username} ({self.role})"
    

    
class Blog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    title = models.CharField(max_length=255)
    description = models.CharField(max_length=500)
    content = models.TextField()
    likes = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="liked_blogs", blank=True)
    created_at =  models.DateTimeField(auto_now_add= True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

class BlogView(models.Model):
    blog = models.ForeignKey(Blog, on_delete=models.CASCADE, related_name="views")
    viewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="blog_views")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-viewed_at"]

    def __str__(self):
        who = self.viewer.username if self.viewer else (self.ip_address or "Anonymous")
        return f"{who} viewed '{self.blog.title}'"

    
class Comment(models.Model):
    blog = models.ForeignKey(Blog, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.author.username} on {self.blog.title}"


