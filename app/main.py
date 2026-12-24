from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import register_exception_handlers
from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.jobs import router as jobs_router
from app.routers.recruiters import router as recruiters_router
from app.routers.recruiter_applications import router as recruiter_applications_router
from app.routers.cvs import router as cvs_router
from app.routers.cv_templates import router as cv_templates_router, taxonomy_router as cv_template_taxonomy_router
from app.routers.applications import router as applications_router
from app.routers.candidate_applications import router as candidate_applications_router
from app.routers.admin import router as admin_router
from app.routers.admin_cv_templates import router as admin_cv_templates_router
from app.routers.admin_applications import router as admin_applications_router
from app.routers.admin_cvs import router as admin_cvs_router
from app.routers.admin_job_taxonomy import router as admin_job_taxonomy_router
from app.routers.saved_jobs import router as saved_jobs_router
from app.routers.matches import router as matches_router
from app.routers.job_recommendations import router as job_recommendations_router
from app.routers.job_taxonomy import router as job_taxonomy_router
from app.routers.notifications import router as notifications_router
from app.routers.subscriptions import router as subscriptions_router
from app.routers.payments import router as payments_router
from app.routers.account import router as account_router
from app.routers.company_follows import router as company_follows_router
from app.routers.public_companies import router as public_companies_router
from app.routers.feedbacks import router as feedbacks_router
from app.routers.candidate_public_profile import router as candidate_public_profile_router
from app.routers.recruiter_talents import router as recruiter_talents_router
from app.routers.connect import router as connect_router

app = FastAPI(
    title="GJob Backend API",
    version="0.3.0",
    description="GJob — AI-powered job matching and recruitment platform",
)

register_exception_handlers(app)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "Origin",
        "X-Requested-With",
    ],
)


app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(recruiters_router, prefix="/api/v1")
app.include_router(recruiter_applications_router, prefix="/api/v1")
app.include_router(cvs_router, prefix="/api/v1")
app.include_router(cv_templates_router, prefix="/api/v1")
app.include_router(cv_template_taxonomy_router, prefix="/api/v1")
app.include_router(applications_router, prefix="/api/v1")
app.include_router(candidate_applications_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(admin_cv_templates_router, prefix="/api/v1")
app.include_router(admin_applications_router, prefix="/api/v1")
app.include_router(admin_cvs_router, prefix="/api/v1")
app.include_router(admin_job_taxonomy_router, prefix="/api/v1")
app.include_router(saved_jobs_router, prefix="/api/v1")
app.include_router(matches_router, prefix="/api/v1")
app.include_router(job_recommendations_router, prefix="/api/v1")
app.include_router(job_taxonomy_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(subscriptions_router, prefix="/api/v1")
app.include_router(payments_router, prefix="/api/v1")
app.include_router(account_router, prefix="/api/v1")
app.include_router(company_follows_router, prefix="/api/v1")
app.include_router(public_companies_router, prefix="/api/v1")
app.include_router(feedbacks_router, prefix="/api/v1")
app.include_router(candidate_public_profile_router, prefix="/api/v1")
app.include_router(recruiter_talents_router, prefix="/api/v1")
app.include_router(connect_router, prefix="/api/v1")



@app.get("/", tags=["Health"])
def root():
    return {"message": "GJob Backend is running", "version": "0.3.0"}


@app.get("/health/db", tags=["Health"])
def database_health():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        return {
            "database": "connected",
            "result": result.scalar(),
        }
