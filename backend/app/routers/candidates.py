from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db import get_db
from app.link_classifier import classify_link
from app.models import Candidate, Link, Role
from app.pdf_parser import extract_text_and_links

router = APIRouter(prefix="/roles", tags=["candidates"])


def _candidate_out(candidate: Candidate, text_preview_len: int = 300) -> dict:
    return {
        "candidate_id": candidate.id,
        "filename": candidate.filename,
        "text_preview": candidate.raw_text[:text_preview_len],
        "links": [{"url": link.url, "platform": link.platform} for link in candidate.links],
    }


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

    candidates_out = []
    for f in files:
        content = await f.read()
        text, urls = extract_text_and_links(content)

        candidate = Candidate(role_id=role.id, filename=f.filename, raw_text=text)
        db.add(candidate)
        db.flush()

        for url in urls:
            db.add(Link(candidate_id=candidate.id, url=url, platform=classify_link(url)))
        db.flush()

        candidates_out.append(_candidate_out(candidate))

    db.commit()
    return {"role_id": role.id, "title": role.title, "candidates": candidates_out}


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
