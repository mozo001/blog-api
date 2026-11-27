# blog/views.py
from datetime import timedelta
from functools import wraps

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Blog, BlogView, Comment
from .permissions import IsAdminRole, IsOwnerOrReadOnly
from .serializers import BlogSerializer, CommentSerializer, RegisterSerializer

User = get_user_model()


def _get_client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def _record_blog_view(request, blog):
    viewed_blogs = request.session.get("viewed_blogs", [])
    blog_key = str(blog.pk)
    if blog_key in viewed_blogs:
        return
    BlogView.objects.create(
        blog=blog,
        viewer=request.user if request.user.is_authenticated else None,
        ip_address=_get_client_ip(request),
    )
    viewed_blogs.append(blog_key)
    request.session["viewed_blogs"] = viewed_blogs


def admin_role_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_admin_role:
            raise PermissionDenied("Admin access required.")
        return view_func(request, *args, **kwargs)
    return _wrapped


def revoke_user_tokens(user):
    try:
        outstanding_tokens = apps.get_model("token_blacklist", "OutstandingToken")
        blacklisted_tokens = apps.get_model("token_blacklist", "BlacklistedToken")
    except LookupError:
        return

    for token in outstanding_tokens.objects.filter(user=user):
        blacklisted_tokens.objects.get_or_create(token=token)


def _build_dashboard_metrics():
    now = timezone.now()
    last_24h = now - timedelta(hours=24)
    last_7d = now - timedelta(days=7)

    top_blogs = (
        Blog.objects.select_related("author")
        .annotate(
            total_views=Count("views", distinct=True),
            total_likes=Count("likes", distinct=True),
            total_comments=Count("comments", distinct=True),
        )
        .order_by("-total_views", "-total_likes")[:10]
    )

    recent_views = BlogView.objects.select_related("blog", "viewer")[:25]
    users = User.objects.annotate(blog_count=Count("blogs")).order_by("-date_joined")

    return {
        "total_users": User.objects.count(),
        "active_users": User.objects.filter(is_blocked=False).count(),
        "blocked_users": User.objects.filter(is_blocked=True).count(),
        "total_blogs": Blog.objects.count(),
        "total_views": BlogView.objects.count(),
        "views_24h": BlogView.objects.filter(viewed_at__gte=last_24h).count(),
        "views_7d": BlogView.objects.filter(viewed_at__gte=last_7d).count(),
        "total_likes": Blog.likes.through.objects.count(),
        "total_comments": Comment.objects.count(),
        "top_blogs": top_blogs,
        "recent_views": recent_views,
        "users": users,
    }


# ==========================================
# HTML TEMPLATE VIEWS
# ==========================================

from django.contrib.auth import login as auth_login
from .otp_utils import send_registration_otp, verify_and_consume_otp


def login_view(request):
    if request.method == "POST":
        identifier = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not identifier or not password:
            return render(request, "login.html", {"error": "Email/username and password are required."})

        user = (
            User.objects.filter(email__iexact=identifier).first()
            or User.objects.filter(username__iexact=identifier).first()
        )

        if user is None or not user.check_password(password):
            return render(request, "login.html", {"error": "Invalid credentials."})

        if getattr(user, "is_blocked", False) or not user.is_active:
            return render(request, "login.html", {"error": "Your account is blocked or inactive."})

        auth_login(request, user)
        return redirect("blog_list")

    return render(request, "login.html")


def register_request_otp(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        password2 = request.POST.get("password2", "")
        role = request.POST.get("role", User.Role.AUTHOR)

        # Prevent self-assigning admin role via public registration
        if role not in (User.Role.READER, User.Role.AUTHOR):
            role = User.Role.AUTHOR

        if not username or not email or not password:
            return render(request, "register.html", {"error": "Username, email, and password are required."})

        if password != password2:
            return render(request, "register.html", {"error": "Passwords do not match."})

        if User.objects.filter(username__iexact=username).exists() or User.objects.filter(email__iexact=email).exists():
            return render(request, "register.html", {"error": "A user with that username or email already exists."})

        # Stored in cache only — nothing is written to the database yet
        send_registration_otp(username=username, email=email, raw_password=password, role=role)
        request.session["pending_otp_email"] = email
        messages.info(request, f"A 6-digit OTP was sent to {email}. Verify it to complete registration.")
        return redirect("verify_otp")

    return render(request, "register.html")


def verify_otp_view(request):
    email = request.session.get("pending_otp_email", "")

    if request.method == "POST":
        email = request.POST.get("email", email).strip().lower()
        otp_code = request.POST.get("otp", "").strip()

        pending = verify_and_consume_otp(email, otp_code)
        if not pending:
            return render(
                request,
                "verify_otp.html",
                {"email": email, "error": "Invalid or expired OTP. Please try again or re-register."},
            )

        if User.objects.filter(username__iexact=pending["username"]).exists() or User.objects.filter(email__iexact=pending["email"]).exists():
            return render(
                request,
                "verify_otp.html",
                {"email": email, "error": "This username or email was already registered."},
            )

        # User is created and saved in the database ONLY after OTP verification succeeds
        user = User.objects.create_user(
            email=pending["email"],
            username=pending["username"],
            password=pending["raw_password"],
            role=pending["role"],
        )
        request.session.pop("pending_otp_email", None)
        auth_login(request, user)
        messages.success(request, "Account verified and created successfully.")
        return redirect("blog_list")

    return render(request, "verify_otp.html", {"email": email})


def admin_login_view(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        user = User.objects.filter(email=email).first()
        if user and user.check_password(password) and user.is_active and not user.is_blocked and user.is_admin_role:
            auth_login(request, user)
            return redirect("admin_dashboard")
        return render(request, "admin_login.html", {"error": "Invalid admin credentials or insufficient privileges."})
    return render(request, "admin_login.html")



def blog_toggle_like(request, pk):
    if not request.user.is_authenticated:
        return redirect("login_view")
    if getattr(request.user, "is_blocked", False):
        raise PermissionDenied("Your account is blocked.")

    blog = get_object_or_404(Blog, pk=pk)
    if request.method == "POST":
        if blog.likes.filter(pk=request.user.pk).exists():
            blog.likes.remove(request.user)
        else:
            blog.likes.add(request.user)
    return redirect("blog_detail", pk=blog.pk)


def blog_add_comment(request, pk):
    if not request.user.is_authenticated:
        return redirect("login_view")
    if getattr(request.user, "is_blocked", False):
        raise PermissionDenied("Your account is blocked.")

    blog = get_object_or_404(Blog, pk=pk)
    if request.method == "POST":
        body = request.POST.get("body", "").strip()
        if body:
            Comment.objects.create(blog=blog, author=request.user, body=body)
    return redirect("blog_detail", pk=blog.pk)
@admin_role_required
def admin_grant_admin_role(request):
    if request.method == "POST":
        user_id = request.POST.get("user_id")
        target_user = get_object_or_404(User, pk=user_id)
        target_user.role = User.Role.ADMIN
        target_user.is_staff = True
        target_user.save(update_fields=["role", "is_staff"])
        messages.success(request, f"{target_user.username} has been approved as an Admin.")
    return redirect("admin_dashboard")


def logout_view(request):
    if request.method == "POST":
        auth_logout(request)
    return redirect("blog_list")


@admin_role_required
def admin_dashboard(request):
    context = _build_dashboard_metrics()
    return render(request, "admin_dashboard.html", context)


@admin_role_required
def admin_blog_viewers(request, pk):
    blog = get_object_or_404(Blog, pk=pk)
    viewers = BlogView.objects.filter(blog=blog).select_related("viewer")
    return render(request, "admin_blog_viewers.html", {"blog": blog, "viewers": viewers})


@admin_role_required
def admin_toggle_block_user(request, user_id):
    target_user = get_object_or_404(User, pk=user_id)
    if request.method == "POST" and target_user != request.user and not target_user.is_superuser:
        if target_user.is_blocked:
            target_user.unblock()
        else:
            target_user.block()
            revoke_user_tokens(target_user)
    return redirect("admin_dashboard")


def blog_list(request):
    blogs = Blog.objects.select_related("author").prefetch_related("likes", "comments")
    return render(request, "index.html", {"blogs": blogs})



def blog_create(request):
    if not request.user.is_authenticated:
        return redirect("login_view")
    if getattr(request.user, "is_blocked", False):
        raise PermissionDenied("Your account is blocked.")

    if request.method == "POST":
        Blog.objects.create(
            author=request.user,
            title=request.POST.get("title", "").strip(),
            description=request.POST.get("description", "").strip(),
            content=request.POST.get("content", "").strip(),
        )
        return redirect("blog_list")
    return render(request, "create_blog.html")


def blog_detail(request, pk):
    blog = get_object_or_404(
        Blog.objects.select_related("author").prefetch_related("likes", "comments__author"),
        pk=pk,
    )
    _record_blog_view(request, blog)
    user_liked = request.user.is_authenticated and blog.likes.filter(pk=request.user.pk).exists()
    can_manage = request.user.is_authenticated and blog.author == request.user
    return render(
        request,
        "blog_detail.html",
        {
            "blog": blog,
            "user_liked": user_liked,
            "can_manage": can_manage,
        },
    )


def blog_update(request, pk):
    blog = get_object_or_404(Blog, pk=pk)
    if not request.user.is_authenticated or blog.author != request.user:
        raise PermissionDenied("You can only edit blogs you created.")

    if request.method == "POST":
        method = request.POST.get("_method")
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "").strip()
        content = request.POST.get("content", "").strip()

        if method == "PUT":
            if title and description and content:
                blog.title = title
                blog.description = description
                blog.content = content
                blog.save()
                return redirect("blog_detail", pk=blog.pk)

        elif method == "PATCH":
            if title:
                blog.title = title
            if description:
                blog.description = description
            if content:
                blog.content = content
            blog.save()
            return redirect("blog_detail", pk=blog.pk)

    return render(request, "update_blog.html", {"blog": blog})


def blog_delete(request, pk):
    blog = get_object_or_404(Blog, pk=pk)
    if not request.user.is_authenticated or blog.author != request.user:
        raise PermissionDenied("You can only delete blogs you created.")

    if request.method == "POST":
        blog.delete()
        return redirect("blog_list")
    return redirect("blog_detail", pk=blog.pk)


# ==========================================
# DRF AUTH ENDPOINTS
# ==========================================

@api_view(["POST"])
@permission_classes([AllowAny])
def api_register(request):
    serializer = RegisterSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "message": "User registered successfully.",
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "username": user.username,
                    "role": user.role,
                },
                "tokens": {
                    "access": str(refresh.access_token),
                    "refresh": str(refresh),
                },
            },
            status=status.HTTP_201_CREATED,
        )
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["POST"])
@permission_classes([AllowAny])
def api_login(request):
    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")

    if not email or not password:
        return Response(
            {"detail": "Email and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.filter(email=email).first()
    if user is None or not user.check_password(password):
        return Response(
            {"detail": "Invalid credentials."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if getattr(user, "is_blocked", False) or not user.is_active:
        return Response(
            {"detail": "User account is blocked or inactive."},
            status=status.HTTP_403_FORBIDDEN,
        )

    refresh = RefreshToken.for_user(user)
    return Response(
        {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": {
                "id": str(user.id),
                "email": user.email,
                "username": user.username,
                "role": user.role,
            },
        },
        status=status.HTTP_200_OK,
    )


# ==========================================
# DRF ADMIN DASHBOARD & MODERATION ENDPOINTS
# ==========================================

@api_view(["GET"])
@permission_classes([IsAdminRole])
def api_admin_dashboard(request):
    data = _build_dashboard_metrics()
    return Response(
        {
            "summary": {
                "total_users": data["total_users"],
                "active_users": data["active_users"],
                "blocked_users": data["blocked_users"],
                "total_blogs": data["total_blogs"],
                "total_views": data["total_views"],
                "views_24h": data["views_24h"],
                "views_7d": data["views_7d"],
                "total_likes": data["total_likes"],
                "total_comments": data["total_comments"],
            },
            "top_blogs": [
                {
                    "id": str(b.id),
                    "title": b.title,
                    "author": b.author.username if b.author else None,
                    "views": b.total_views,
                    "likes": b.total_likes,
                    "comments": b.total_comments,
                }
                for b in data["top_blogs"]
            ],
            "recent_views": [
                {
                    "blog_id": str(v.blog_id),
                    "blog_title": v.blog.title,
                    "viewer": v.viewer.username if v.viewer else "Anonymous",
                    "ip_address": v.ip_address,
                    "viewed_at": v.viewed_at,
                }
                for v in data["recent_views"]
            ],
        }
    )


@api_view(["GET"])
@permission_classes([IsAdminRole])
def api_admin_blog_viewers(request, pk):
    blog = get_object_or_404(Blog, pk=pk)
    viewers = blog.views.select_related("viewer")
    return Response(
        {
            "blog_id": str(blog.id),
            "blog_title": blog.title,
            "total_views": viewers.count(),
            "viewers": [
                {
                    "viewer_id": str(v.viewer_id) if v.viewer_id else None,
                    "username": v.viewer.username if v.viewer else "Anonymous",
                    "email": v.viewer.email if v.viewer else None,
                    "ip_address": v.ip_address,
                    "viewed_at": v.viewed_at,
                }
                for v in viewers
            ],
        }
    )


@api_view(["POST"])
@permission_classes([IsAdminRole])
def api_admin_toggle_block_user(request, user_id):
    target_user = get_object_or_404(User, pk=user_id)
    if target_user == request.user or target_user.is_superuser:
        return Response(
            {"detail": "Cannot block yourself or a superuser."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if target_user.is_blocked:
        target_user.unblock()
        action = "unblocked"
    else:
        target_user.block()
        revoke_user_tokens(target_user)
        action = "blocked"

    return Response(
        {
            "user_id": str(target_user.id),
            "username": target_user.username,
            "is_blocked": target_user.is_blocked,
            "status": action,
        }
    )
@api_view(["POST"])
@permission_classes([AllowAny])
def api_register_request_otp(request):
    username = request.data.get("username", "").strip()
    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")
    password2 = request.data.get("password2", password)
    role = request.data.get("role", User.Role.AUTHOR)

    if role not in (User.Role.READER, User.Role.AUTHOR):
        role = User.Role.AUTHOR

    if not username or not email or not password:
        return Response(
            {"detail": "username, email, and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if password != password2:
        return Response(
            {"detail": "Passwords do not match."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if User.objects.filter(username__iexact=username).exists() or User.objects.filter(email__iexact=email).exists():
        return Response(
            {"detail": "A user with that username or email already exists."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    send_registration_otp(username=username, email=email, raw_password=password, role=role)
    return Response(
        {"detail": "OTP sent. Verify the OTP to complete registration."},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def api_register_verify_otp(request):
    email = request.data.get("email", "").strip().lower()
    otp_code = str(request.data.get("otp", "")).strip()

    pending = verify_and_consume_otp(email, otp_code)
    if not pending:
        return Response(
            {"detail": "Invalid or expired OTP."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if User.objects.filter(username__iexact=pending["username"]).exists() or User.objects.filter(email__iexact=pending["email"]).exists():
        return Response(
            {"detail": "User already exists."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.create_user(
        email=pending["email"],
        username=pending["username"],
        password=pending["raw_password"],
        role=pending["role"],
    )
    refresh = RefreshToken.for_user(user)
    return Response(
        {
            "message": "Account verified and created.",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "username": user.username,
                "role": user.role,
            },
            "tokens": {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([IsAdminRole])
def api_admin_grant_admin_role(request, user_id):
    target_user = get_object_or_404(User, pk=user_id)
    target_user.role = User.Role.ADMIN
    target_user.is_staff = True
    target_user.save(update_fields=["role", "is_staff"])
    return Response(
        {
            "user_id": str(target_user.id),
            "username": target_user.username,
            "role": target_user.role,
            "message": "User granted admin role.",
        },
        status=status.HTTP_200_OK,
    )

# ==========================================
# DRF BLOG POSTS, LIKES & COMMENTS ENDPOINTS
# ==========================================

@api_view(["GET", "POST"])
@permission_classes([IsOwnerOrReadOnly])
def api_blog_posts(request):
    if request.method == "GET":
        blogs = Blog.objects.select_related("author").prefetch_related("likes", "comments__author")
        serializer = BlogSerializer(blogs, many=True)
        return Response(serializer.data)

    serializer = BlogSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save(author=request.user)
        return Response(
            {"message": "Blog created successfully", "data": serializer.data},
            status=status.HTTP_201_CREATED,
        )
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsOwnerOrReadOnly])
def api_blog_post_detail(request, pk):
    blog = get_object_or_404(Blog, pk=pk)

    if request.method == "GET":
        _record_blog_view(request, blog)
        return Response(BlogSerializer(blog).data)

    permission = IsOwnerOrReadOnly()
    if not permission.has_object_permission(request, None, blog):
        return Response(
            {"detail": "You do not have permission to modify or delete this post."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if request.method == "PUT":
        serializer = BlogSerializer(blog, data=request.data)
    elif request.method == "PATCH":
        serializer = BlogSerializer(blog, data=request.data, partial=True)
    elif request.method == "DELETE":
        blog.delete()
        return Response({"message": "Blog deleted successfully"}, status=status.HTTP_204_NO_CONTENT)

    if serializer.is_valid():
        serializer.save()
        return Response(
            {"message": "Blog updated successfully", "data": serializer.data},
            status=status.HTTP_200_OK,
        )
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated])
def api_blog_post_like(request, pk):
    if getattr(request.user, "is_blocked", False):
        return Response({"detail": "Account is blocked."}, status=status.HTTP_403_FORBIDDEN)

    blog = get_object_or_404(Blog, pk=pk)

    if request.method == "POST":
        if blog.likes.filter(pk=request.user.pk).exists():
            return Response(
                {"detail": "You have already liked this post.", "likes_count": blog.likes.count()},
                status=status.HTTP_400_BAD_REQUEST,
            )
        blog.likes.add(request.user)
        return Response(
            {"liked": True, "likes_count": blog.likes.count()},
            status=status.HTTP_200_OK,
        )

    # DELETE -> unlike
    if not blog.likes.filter(pk=request.user.pk).exists():
        return Response(
            {"detail": "You have not liked this post.", "likes_count": blog.likes.count()},
            status=status.HTTP_400_BAD_REQUEST,
        )
    blog.likes.remove(request.user)
    return Response(
        {"liked": False, "likes_count": blog.likes.count()},
        status=status.HTTP_200_OK,
    )


@api_view(["GET", "POST"])
@permission_classes([IsOwnerOrReadOnly])
def api_blog_post_comments(request, pk):
    blog = get_object_or_404(Blog, pk=pk)

    if request.method == "GET":
        comments = blog.comments.select_related("author")
        return Response(CommentSerializer(comments, many=True).data)

    serializer = CommentSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save(blog=blog, author=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["PUT", "PATCH", "DELETE"])
@permission_classes([IsOwnerOrReadOnly])
def api_comment_detail(request, pk):
    comment = get_object_or_404(Comment, pk=pk)
    permission = IsOwnerOrReadOnly()
    if not permission.has_object_permission(request, None, comment):
        return Response(
            {"detail": "You can only modify or delete your own comments."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if request.method == "PUT":
        serializer = CommentSerializer(comment, data=request.data)
    elif request.method == "PATCH":
        serializer = CommentSerializer(comment, data=request.data, partial=True)
    elif request.method == "DELETE":
        comment.delete()
        return Response({"message": "Comment deleted successfully"}, status=status.HTTP_204_NO_CONTENT)

    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

