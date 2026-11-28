# Blog REST API & Web Platform (Django 6.1.3 + DRF + SimpleJWT)

A production-grade blogging platform built with **Django 6.1.3**, **Django REST Framework (DRF)**, **SimpleJWT**, **drf-spectacular** (OpenAPI/Swagger), **Neon PostgreSQL**, **WhiteNoise**, and **Docker**. It provides both server-rendered HTML template views (with session authentication and admin/dashboard routes) and a complete REST API with JWT authentication, OTP verification, role-based access control (RBAC), object-level ownership permissions, post likes, comment management, and engagement analytics.

---

## Features & Parity Between Templates and DRF API

Every core user and moderator/admin feature available in the HTML template views is exposed through equivalent DRF API endpoints so web clients, mobile apps, and API consumers share the same domain logic and permissions:

| Feature / Workflow | HTML Template / Admin Route | DRF REST API Endpoint | Access / Permissions |
| :--- | :--- | :--- | :--- |
| **Register & Request OTP** | `/register/` | `POST /api/auth/register/request-otp/` | Public (`AllowAny`) |
| **Verify OTP & Activate Account** | `/verify-otp/` | `POST /api/auth/register/verify-otp/` | Public (`AllowAny`) |
| **Login & Logout** | `/login/`, `/logout/` | `POST /api/auth/token/`, `POST /api/auth/token/refresh/`, `POST /api/auth/logout/` | Public login; Authenticated logout/blacklist |
| **Current User Profile** | `/profile/` | `GET / PATCH /api/auth/me/` | Authenticated (`IsAuthenticated`) |
| **List & Search Blog Posts** | `/` | `GET /api/posts/` | Public (`AllowAny` / `IsAuthenticatedOrReadOnly`) |
| **Create Blog Post** | `/posts/create/` | `POST /api/posts/` | Authenticated (`IsAuthenticated`) |
| **Post Detail & View Tracking** | `/posts/<slug>/` | `GET /api/posts/<slug>/` | Public read; view counter incremented |
| **Update / Delete Blog Post** | `/posts/<slug>/edit/`, `/posts/<slug>/delete/` | `PUT / PATCH / DELETE /api/posts/<slug>/` | Author (`IsOwnerOrAdmin`) or Admin |
| **Like / Unlike Post** | `POST /posts/<slug>/like/` | `POST /api/posts/<slug>/like/` | Authenticated (`IsAuthenticated`) |
| **Create / List / Delete Comments** | `POST /posts/<slug>/comment/`, `POST /comments/<id>/delete/` | `GET / POST /api/posts/<slug>/comments/`, `DELETE /api/comments/<id>/` | Public read; Authenticated create; Author/Admin delete |
| **Admin / Staff Dashboard & Django Admin** | `/admin/`, `/dashboard/` | `GET /api/admin/analytics/`, `GET / PATCH /api/admin/users/` | Staff / Admin (`IsAdminUser` / RBAC role check) |
| **Interactive API Docs & Schema** | — | `GET /api/schema/`, `GET /api/docs/` | Public or configured via `SPECTACULAR_SETTINGS` |

---

## Project Structure

```text
blog-api/
├── blog/
│   ├── migrations/
│   ├── templates/
│   │   └── blog/
│   ├── __init__.py
│   ├── admin.py
│   ├── apps.py
│   ├── middleware.py
│   ├── models.py          # Custom User, Blog, Comment, PostLike, OTPVerification
│   ├── otp_utils.py       # OTP generation, hashing/expiry, and email dispatch
│   ├── permissions.py     # IsOwnerOrAdmin, IsAdminRole, etc.
│   ├── serializers.py     # Auth, OTP, User, Blog, Comment, Analytics serializers
│   ├── tests.py
│   ├── urls.py            # Template + Admin dashboard + DRF API routes
│   ├── utils.py
│   └── views.py           # Template views + DRF ViewSets / APIViews
├── src/
│   ├── templates/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py        # Environment-driven config, Neon DB, WhiteNoise, JWT
│   ├── urls.py            # Root URL routing (/admin/, blog routes, /api/)
│   └── wsgi.py            # WSGI entrypoint (`application` and `app`)
├── static/
├── .env.example
├── docker-compose.yaml
├── Dockerfile
├── manage.py
├── requirements.txt
├── vercel.json
└── wsgi.py                # Root WSGI entrypoint for serverless/WSGI hosts