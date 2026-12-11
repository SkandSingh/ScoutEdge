import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import MAX_UPLOAD_BYTES, PDF_PARSING_CONCURRENCY
from app.db import get_db
from app.link_classifier import classify_link
from app.models import Candidate, Link, Role
from app.pdf_parser import PDFExtractionError, extract_text_and_links

router = APIRouter(prefix="/roles", tags=["candidates"])


def _candidate_out(candidate: Candidate, text_preview_len: int = 300) -> dict:
    return {
        "candidate_id": candidate.id,
        "filename": candidate.filename,
        "text_preview": candidate.raw_text[:text_preview_len],
        "processing_status": candidate.processing_status,
        "processing_stage": candidate.processing_stage,
        "processing_error": candidate.processing_error,
        "links": [{"url": link.url, "platform": link.platform} for link in candidate.links],
    }


async def _read_and_extract(
    file: UploadFile, parse_semaphore: asyncio.Semaphore
) -> tuple[str, str, list[str], str | None]:
    """Read and parse a file without letting one bad PDF fail the whole batch."""
    filename = file.filename or "resume.pdf"
    try:
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            maximum_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
            return filename, "", [], f"The uploaded PDF exceeds the {maximum_mb} MB limit"
        async with parse_semaphore:
            text, urls = await asyncio.to_thread(extract_text_and_links, content)
        return filename, text, urls, None
    except PDFExtractionError as exc:
        return filename, "", [], str(exc)
    except Exception:
        # Keep parser internals out of the public API while still allowing all
        # other independently uploaded resumes to continue.
        return filename, "", [], "The uploaded file could not be processed as a PDF"


@router.post("/upload")
async def upload_resumes(
    title: str = Form(...),
    requirements: str = Form(...),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    for f in files:
        if not (f.filename or "").lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail=f"{f.filename} is not a PDF")

    role = Role(title=title, requirements=requirements)
    db.add(role)
    db.flush()

    # PDF parsing is CPU/blocking-library work.  Parse each uploaded document
    # independently in worker threads so a large batch is not serialized.
    parse_semaphore = asyncio.Semaphore(PDF_PARSING_CONCURRENCY)
    extracted_files = await asyncio.gather(
        *(_read_and_extract(file, parse_semaphore) for file in files)
    )

    candidates_out = []
    upload_errors = []
    for filename, text, urls, extraction_error in extracted_files:
        candidate = Candidate(
            role_id=role.id,
            filename=filename,
            raw_text=text,
            processing_status="error" if extraction_error else "queued",
            processing_stage="parsing" if extraction_error else "queued",
            processing_error=extraction_error,
            processing_completed_at=datetime.now(timezone.utc) if extraction_error else None,
        )
        db.add(candidate)
        db.flush()

        if extraction_error:
            upload_errors.append({"candidate_id": candidate.id, "filename": filename, "detail": extraction_error})
        else:
            for url in urls:
                db.add(Link(candidate_id=candidate.id, url=url, platform=classify_link(url)))
        db.flush()

        candidates_out.append(_candidate_out(candidate))

    db.commit()
    return {
        "role_id": role.id,
        "title": role.title,
        "candidates": candidates_out,
        "upload_errors": upload_errors,
    }


@router.get("/{role_id}/candidates")
def list_candidates(role_id: int, db: Session = Depends(get_db)):
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")

    return {
        "role_id": role.id,
        "title": role.title,
        "candidates": [_candidate_out(c) for c in role.candidates],
    }
