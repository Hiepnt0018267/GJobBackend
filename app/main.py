from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.database import engine
from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.jobs import router as jobs_router
from app.routers.recruiters import router as recruiters_router
from app.routers.recruiter_applications import router as recruiter_applications_router
from app.routers.cvs import router as cvs_router
from app.routers.cv_templates import router as cv_templates_router
from app.routers.applications import router as applications_router
from app.routers.candidate_applications import router as candidate_applications_router
from app.routers.admin import router as admin_router
from app.routers.admin_cv_templates import router as admin_cv_templates_router
from app.routers.admin_applications import router as admin_applications_router
from app.routers.admin_cvs import router as admin_cvs_router
from app.routers.saved_jobs import router as saved_jobs_router
from app.routers.matches import router as matches_router
from app.routers.job_recommendations import router as job_recommendations_router
from app.routers.notifications import router as notifications_router
from app.routers.subscriptions import router as subscriptions_router
from app.routers.payments import router as payments_router
from app.routers.account import router as account_router

app = FastAPI(
    title="GJob Backend API",
    version="0.3.0",
    description="GJob â€” AI-powered job matching and recruitment platform",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(recruiters_router, prefix="/api/v1")
app.include_router(recruiter_applications_router, prefix="/api/v1")
app.include_router(cvs_router, prefix="/api/v1")
app.include_router(cv_templates_router, prefix="/api/v1")
app.include_router(applications_router, prefix="/api/v1")
app.include_router(candidate_applications_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(admin_cv_templates_router, prefix="/api/v1")
app.include_router(admin_applications_router, prefix="/api/v1")
app.include_router(admin_cvs_router, prefix="/api/v1")
app.include_router(saved_jobs_router, prefix="/api/v1")
app.include_router(matches_router, prefix="/api/v1")
app.include_router(job_recommendations_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(subscriptions_router, prefix="/api/v1")
app.include_router(payments_router, prefix="/api/v1")
app.include_router(account_router, prefix="/api/v1")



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
