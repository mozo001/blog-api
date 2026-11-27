# blog/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # Auth API Endpoints
    path("api/auth/register/", views.api_register, name="api_auth_register"),
    path("api/auth/login/", views.api_login, name="api_auth_login"),

    # Blog Posts, Likes & Comments API Endpoints
    path("api/blog/posts/", views.api_blog_posts, name="api_blog_posts"),
    path("api/blog/posts/<uuid:pk>/", views.api_blog_post_detail, name="api_blog_post_detail"),
    path("api/blog/posts/<uuid:pk>/like/", views.api_blog_post_like, name="api_blog_post_like"),
    path("api/blog/posts/<uuid:pk>/comments/", views.api_blog_post_comments, name="api_blog_post_comments"),
    path("api/blog/comments/<uuid:pk>/", views.api_comment_detail, name="api_comment_detail"),

    # Admin Analytics & Moderation API Endpoints
    path("api/admin/dashboard/", views.api_admin_dashboard, name="api_admin_dashboard"),
    path("api/admin/blogs/<uuid:pk>/viewers/", views.api_admin_blog_viewers, name="api_admin_blog_viewers"),
    path("api/admin/users/<uuid:user_id>/toggle-block/", views.api_admin_toggle_block_user, name="api_admin_toggle_block_user"),
    path("api/auth/register/otp/", views.api_register_request_otp, name="api_register_otp"),
    path("api/auth/register/verify/", views.api_register_verify_otp, name="api_register_verify"),
    path("api/admin/users/<uuid:user_id>/grant-admin/", views.api_admin_grant_admin_role, name="api_admin_grant_admin_role"),

    # HTML Template Routes
    path("", views.blog_list, name="blog_list"),
    path("create/", views.blog_create, name="blog_create"),
    path("<uuid:pk>/", views.blog_detail, name="blog_detail"),
    path("<uuid:pk>/update/", views.blog_update, name="blog_update"),
    path("<uuid:pk>/delete/", views.blog_delete, name="blog_delete"),
    path("dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("dashboard/blogs/<uuid:pk>/viewers/", views.admin_blog_viewers, name="admin_blog_viewers"),
    path("dashboard/users/<uuid:user_id>/toggle-block/", views.admin_toggle_block_user, name="admin_toggle_block_user"),
    path("login/", views.login_view, name="login_view"),
    path("register/", views.register_request_otp, name="register_otp"),
    path("logout/", views.logout_view, name="logout_view"),
    path("admin-panel/login/", views.admin_login_view, name="admin_login_view"),
    path("dashboard/grant-admin/", views.admin_grant_admin_role, name="admin_grant_admin_role"),
    path("verify-otp/", views.verify_otp_view, name="verify_otp"),
    path("<uuid:pk>/like/", views.blog_toggle_like, name="blog_like"),
    path("<uuid:pk>/comment/", views.blog_add_comment, name="blog_comment"),
]


