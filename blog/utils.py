from .models import BlogView, Blog

def get_client_ip(request) -> str | None:
    xff = request.Meta.get("HTTP_X_FORWARDED_FOR")

    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")

def record_blog_view(request, blog: Blog):
    viewed_blogs = request.session.get("viewed_blogs", [])
    if blog.pk in viewed_blogs:
        return

    BlogView.objects.create(
        blog=blog,
        viewer=request.user if request.user.is_authenticated else None,
        ip_address=get_client_ip(request),

    )
    viewed_blogs.append(blog.pk)
    request.session["viewed_blogs"] = viewed_blogs