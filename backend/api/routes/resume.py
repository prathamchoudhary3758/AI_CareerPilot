import json
import uuid
from datetime import datetime, timezone
from typing import Optional, List
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import BaseModel
from backend.models.schemas import (
    ResumeAnalysisResult,
    ResumeAnalysisRequest,
    ResumeValidationResult,
    CandidateProfile,
    ScoreBreakdown,
    BulletRewriteSuggestion
)
from backend.core.state import session_manager
from backend.tools.pdf_parser import extract_text_from_bytes, inspect_document_layout
from backend.tools.resume_validator import validate_resume_document
from backend.agents.resume_agent import resume_agent, DEFAULT_TARGET_JOB

router = APIRouter(prefix="/resume", tags=["Resume"])


def _parse_requirements_param(raw: Optional[str]) -> List[str]:
    if not raw or not raw.strip():
        return []
    stripped = raw.strip()
    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass
    return [item.strip() for item in stripped.split(",") if item.strip()]


@router.post("/upload", response_model=ResumeAnalysisResult)
async def upload_resume(
    file: UploadFile = File(...),
    session_id: Optional[str] = Form("default-session"),
    target_job_title: Optional[str] = Form(None),
    target_job_description: Optional[str] = Form(None),
    target_requirements: Optional[str] = Form(None),
):
    """Uploads a resume file (PDF, DOCX, or TXT), extracts text with PyMuPDF,

    and runs the RAG ATS scoring agent.
    """
    if not file.filename.lower().endswith(('.pdf', '.docx', '.txt')):
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, and TXT files are supported.")
        
    content = await file.read()
    file_size_kb = round(len(content) / 1024, 2)
    
    # Broadcast upload event
    await session_manager.broadcast_event(
        session_id=session_id,
        event_type="resume_uploaded",
        message=f"Received resume '{file.filename}' ({file_size_kb} KB)",
        data={"filename": file.filename, "size_kb": file_size_kb}
    )
    
    # Extract text using PyMuPDF / python-docx
    raw_text = extract_text_from_bytes(content, file.filename)
    if not raw_text or len(raw_text.strip()) < 20:
        raise HTTPException(
            status_code=422,
            detail="Unable to extract readable text from document. Please ensure the file is not an image-only scan or corrupted."
        )

    # First step: verify via all-MiniLM-L6-v2 embeddings whether uploaded file is a resume
    validation = await validate_resume_document(raw_text, filename=file.filename)
    await session_manager.broadcast_event(
        session_id=session_id,
        event_type="resume_validation" if validation.is_resume else "resume_rejected",
        message=validation.reason,
        data=validation.model_dump(),
    )
    if not validation.is_resume:
        raise HTTPException(status_code=422, detail=validation.reason)

    # Build target job context without leaking DEFAULT_TARGET_JOB requirements into other roles
    parsed_reqs = _parse_requirements_param(target_requirements)
    if target_job_title or target_job_description or parsed_reqs:
        target_job = {
            "id": "custom-target-job",
            "title": target_job_title or "Target Role",
            "company": "Target Employer",
            "location": "",
            "description": target_job_description or target_job_title or "",
            "requirements": parsed_reqs,
        }
    else:
        target_job = dict(DEFAULT_TARGET_JOB)

    # Inspect PDF/DOCX layout structure (columns, tables, page count, sections)
    layout_info = inspect_document_layout(content, file.filename, raw_text)

    # Execute Resume Agent workflow
    analysis_result = await resume_agent.analyze_resume(
        raw_text=raw_text,
        session_id=session_id,
        target_job=target_job,
        layout_info=layout_info,
    )
    analysis_result.validation = validation
    session_manager.update_session(session_id, "validation", validation.model_dump())
    session_manager.update_session(session_id, "analysis_results", analysis_result.model_dump())
    record_resume_in_history(
        session_id=session_id,
        filename=file.filename,
        analysis_result=analysis_result,
        validation=validation,
        layout_info=layout_info,
    )

    return analysis_result


class SwitchResumeRequest(BaseModel):
    session_id: str = "default-session"
    resume_id: str


def record_resume_in_history(
    session_id: str,
    filename: str,
    analysis_result: ResumeAnalysisResult,
    validation: Optional[ResumeValidationResult] = None,
    layout_info: Optional[dict] = None,
) -> str:
    """Save an uploaded resume entry into the session's resume_history and mark it active."""
    session = session_manager.get_session(session_id)
    history = list(session.get("resume_history") or [])
    resume_id = f"res-{uuid.uuid4().hex[:10]}"
    entry = {
        "id": resume_id,
        "filename": filename or f"{analysis_result.profile.full_name}.pdf",
        "candidate_name": analysis_result.profile.full_name,
        "headline": analysis_result.profile.headline or "Candidate Profile",
        "ats_score": analysis_result.score_breakdown.overall_score,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "profile": analysis_result.profile.model_dump(),
        "analysis_results": analysis_result.model_dump(),
        "validation": validation.model_dump() if validation else None,
        "layout_info": layout_info,
    }
    history.insert(0, entry)
    session_manager.update_session(session_id, "resume_history", history)
    session_manager.update_session(session_id, "active_resume_id", resume_id)
    return resume_id


def _ensure_history_backfilled(session_id: str) -> tuple[list, Optional[str]]:
    session = session_manager.get_session(session_id)
    history = list(session.get("resume_history") or [])
    active_id = session.get("active_resume_id")
    if not history and session.get("resume_data"):
        prof = session["resume_data"]
        an = session.get("analysis_results")
        ats = (an.get("score_breakdown", {}) or {}).get("overall_score", 0) if isinstance(an, dict) else 0
        resume_id = f"res-{uuid.uuid4().hex[:10]}"
        history = [{
            "id": resume_id,
            "filename": f"{prof.get('full_name', 'Resume')} (Session)",
            "candidate_name": prof.get("full_name", "Candidate"),
            "headline": prof.get("headline") or "Candidate Profile",
            "ats_score": ats,
            "uploaded_at": session.get("created_at") or datetime.now(timezone.utc).isoformat(),
            "profile": prof,
            "analysis_results": an,
            "validation": session.get("validation"),
            "layout_info": session.get("layout_info"),
        }]
        active_id = resume_id
        session_manager.update_session(session_id, "resume_history", history)
        session_manager.update_session(session_id, "active_resume_id", active_id)
    return history, active_id


@router.get("/list/{session_id}")
async def list_uploaded_resumes(session_id: str):
    """Return total count and metadata for all resumes uploaded in this user's session."""
    history, active_id = _ensure_history_backfilled(session_id)
    items = [
        {
            "id": item["id"],
            "filename": item["filename"],
            "candidate_name": item.get("candidate_name", "Candidate"),
            "headline": item.get("headline", ""),
            "ats_score": item.get("ats_score", 0),
            "uploaded_at": item.get("uploaded_at", ""),
        }
        for item in history
    ]
    return {
        "total_count": len(items),
        "active_resume_id": active_id,
        "resumes": items,
    }


@router.post("/switch")
async def switch_active_resume(request: SwitchResumeRequest):
    """Switch the active resume for a session and clear stale job/interview caches."""
    history, _ = _ensure_history_backfilled(request.session_id)
    target = next((item for item in history if item["id"] == request.resume_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Selected resume not found in session history.")

    session_manager.update_session(request.session_id, "active_resume_id", target["id"])
    session_manager.update_session(request.session_id, "resume_data", target["profile"])
    if target.get("analysis_results"):
        session_manager.update_session(request.session_id, "analysis_results", target["analysis_results"])
    if target.get("validation"):
        session_manager.update_session(request.session_id, "validation", target["validation"])
    if target.get("layout_info"):
        session_manager.update_session(request.session_id, "layout_info", target["layout_info"])

    # Clear derived caches so Jobs & Interview refresh for the newly selected resume
    session_manager.update_session(request.session_id, "matched_jobs", [])
    session_manager.update_session(request.session_id, "target_job", None)
    session_manager.update_session(request.session_id, "interview_session", None)

    return {
        "status": "switched",
        "active_resume_id": target["id"],
        "filename": target["filename"],
        "candidate_name": target.get("candidate_name"),
    }


@router.post("/analyze", response_model=ResumeAnalysisResult)
async def analyze_resume_text(request: ResumeAnalysisRequest):
    """Analyzes or re-scores a resume against a target job description."""
    session = session_manager.get_session(request.session_id)
    
    raw_text = request.raw_resume_text
    validation = None
    if raw_text:
        validation = await validate_resume_document(raw_text)
        await session_manager.broadcast_event(
            session_id=request.session_id,
            event_type="resume_validation" if validation.is_resume else "resume_rejected",
            message=validation.reason,
            data=validation.model_dump(),
        )
        if not validation.is_resume:
            raise HTTPException(status_code=422, detail=validation.reason)
    else:
        # Check if text was previously uploaded in session
        existing_profile = session.get("resume_data")
        if existing_profile and existing_profile.get("raw_text"):
            raw_text = existing_profile["raw_text"]
        else:
            raise HTTPException(
                status_code=400,
                detail="No resume text provided and no previously uploaded resume found in this session."
            )

    if request.target_requirements or request.target_job_description or (
        request.target_job_title and request.target_job_title != DEFAULT_TARGET_JOB["title"]
    ):
        target_job = {
            "id": "custom-target-job",
            "title": request.target_job_title or "Target Role",
            "company": "Target Employer",
            "location": "",
            "description": request.target_job_description or request.target_job_title or "",
            "requirements": list(request.target_requirements or []),
        }
    else:
        target_job = dict(DEFAULT_TARGET_JOB)

    saved_layout = session.get("layout_info") if raw_text == (session.get("resume_data") or {}).get("raw_text") else None
    analysis_result = await resume_agent.analyze_resume(
        raw_text=raw_text,
        session_id=request.session_id,
        target_job=target_job,
        layout_info=saved_layout,
    )
    if validation is not None:
        analysis_result.validation = validation
        session_manager.update_session(request.session_id, "validation", validation.model_dump())
        session_manager.update_session(request.session_id, "analysis_results", analysis_result.model_dump())
    elif session.get("validation"):
        saved_val = session["validation"]
        analysis_result.validation = (
            ResumeValidationResult(**saved_val) if isinstance(saved_val, dict) else saved_val
        )
        session_manager.update_session(request.session_id, "analysis_results", analysis_result.model_dump())

    return analysis_result


@router.get("/profile/{session_id}", response_model=CandidateProfile)
async def get_candidate_profile(session_id: str):
    """Retrieves the extracted candidate profile for a given session."""
    session = session_manager.get_session(session_id)
    profile_data = session.get("resume_data")
    if not profile_data:
        raise HTTPException(status_code=404, detail=f"No profile found for session '{session_id}'")
    return CandidateProfile(**profile_data)


@router.get("/analysis/{session_id}", response_model=ResumeAnalysisResult)
async def get_session_analysis(session_id: str):
    """Retrieves the analysis result for a given session."""
    session = session_manager.get_session(session_id)
    analysis_data = session.get("analysis_results")
    if not analysis_data:
        raise HTTPException(status_code=404, detail=f"No analysis found for session '{session_id}'")
    return ResumeAnalysisResult(**analysis_data)


@router.get("/sample-analysis", response_model=ResumeAnalysisResult)
async def get_sample_analysis():
    """Returns sample analysis data for UI preview."""
    return ResumeAnalysisResult(
        profile=CandidateProfile(
            full_name="Alex Morgan",
            email="alex.morgan@example.com",
            location="San Francisco, CA",
            headline="Senior Full-Stack Engineer & AI Enthusiast",
            summary="Full-stack engineer with 5+ years of experience building scalable distributed web apps and integrating LLM-based microservices.",
            skills=[
                {"name": "Python", "category": "technical", "years_experience": 5.0},
                {"name": "FastAPI", "category": "technical", "years_experience": 3.0},
                {"name": "Next.js / React", "category": "technical", "years_experience": 4.0},
                {"name": "TypeScript", "category": "technical", "years_experience": 4.0},
                {"name": "LangChain & LangGraph", "category": "domain", "years_experience": 1.5},
                {"name": "Docker & Kubernetes", "category": "tool", "years_experience": 3.0}
            ],
            experience=[
                {
                    "title": "Lead Software Engineer",
                    "company": "TechNova Solutions",
                    "location": "San Francisco, CA",
                    "start_date": "2022-01",
                    "end_date": "Present",
                    "bullets": [
                        "Architected an event-driven microservices platform processing 10M+ daily events using FastAPI and Redis.",
                        "Integrated LLM agent pipelines reducing customer support triage times by 42%.",
                        "Mentored a cross-functional team of 6 engineers across front-end and back-end."
                    ]
                }
            ],
            education=[
                {
                    "institution": "University of California, Berkeley",
                    "degree": "B.S. in Computer Science",
                    "graduation_year": "2020"
                }
            ]
        ),
        score_breakdown=ScoreBreakdown(
            overall_score=88,
            skills_match=92,
            experience_relevance=85,
            ats_readability=90,
            action_verbs_metric=84
        ),
        key_strengths=[
            "Strong leadership experience in microservices architecture and high-throughput systems",
            "Demonstrated hands-on experience with modern AI agent workflows (FastAPI + LangGraph)",
            "Clean ATS-compliant chronological structure"
        ],
        missing_skills=[
            "GraphQL schema federation",
            "Advanced vector index tuning (HNSW/IVF)"
        ],
        bullet_suggestions=[
            BulletRewriteSuggestion(
                original_bullet="Worked on customer support AI pipelines to help triage tickets.",
                improved_bullet="Engineered LLM-powered multi-agent triage pipeline, processing 100k+ monthly tickets and reducing median resolution time by 42%.",
                reason="Quantified impact with specific ticket volume and percentage reduction.",
                impact_metric_added=True
            )
        ],
        ats_feedback=[
            "Standard font hierarchy detected with optimal line-height",
            "Contact information easily parseable by standard ATS parsers",
            "No tables or non-standard graphics that might confuse parsers"
        ]
    )
