"""
Legal Saathi - Cases Router (cases.py)
Endpoints: POST /cases, GET /cases, GET /cases/{id}, PATCH /cases/{id}
Manages structured Case objects, entity extraction, and evidence tracking.
Per Part 7 of the Roadmap.
"""

import io
import os
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile, status
from backend.core.auth import enforce_case_ownership, get_current_session
from backend.data.db import db
from backend.safety.input_validation import sanitize_filename
from backend.schemas.case import CaseCreate, CaseEntities, CaseResponse, CaseUpdate, EvidenceItem
from backend.services.engine.extraction import extractor
from backend.services.engine.normalization import normalize_entities

router = APIRouter(tags=["Cases"])


@router.post("/cases", response_model=CaseResponse)
def create_case(
    payload: CaseCreate,
    current_session_id: str = Depends(get_current_session)
):
    """Creates a new structured Case object bounded to the authenticated session."""
    active_session_id = current_session_id
    case_id = f"case_{uuid.uuid4().hex[:10]}"
    
    # Normalize entities if provided
    entities = payload.entities
    if entities:
        entities = normalize_entities(entities)

    default_evidence = [
        EvidenceItem(type="document", description="Written contract, invoice, or agreement", status="needed"),
        EvidenceItem(type="receipt", description="Proof of payment or bank transaction", status="needed"),
        EvidenceItem(type="message", description="Written communication / chat / email record", status="needed")
    ]

    saved_case = db.save_case(
        case_id=case_id,
        session_id=active_session_id,
        issue_type=payload.issue_type,
        title=payload.title or f"{payload.issue_type.title()} Case",
        description=payload.description or "",
        entities=entities,
        evidence=default_evidence,
        consent_status=payload.consent_status
    )
    return saved_case


@router.get("/cases", response_model=List[CaseResponse])
def list_cases(current_session_id: str = Depends(get_current_session)):
    """Lists cases belonging strictly to the active session."""
    return db.list_cases(session_id=current_session_id)


@router.get("/cases/{case_id}", response_model=CaseResponse)
def get_case_by_id(
    case_id: str,
    current_session_id: str = Depends(get_current_session)
):
    """Fetches a single Case by ID with authorization verification (SEC-002)."""
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "case_not_found", "message": f"Case '{case_id}' was not found."}
        )
    enforce_case_ownership(case.session_id, current_session_id)
    return case


@router.patch("/cases/{case_id}", response_model=CaseResponse)
def update_case(
    case_id: str,
    payload: CaseUpdate,
    current_session_id: str = Depends(get_current_session)
):
    """Partially updates a Case with strict ownership verification."""
    existing_case = db.get_case(case_id)
    if not existing_case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "case_not_found", "message": f"Case '{case_id}' was not found."}
        )
    enforce_case_ownership(existing_case.session_id, current_session_id)

    # Merge updates
    updated_issue_type = payload.issue_type or existing_case.issue_type
    updated_title = payload.title or existing_case.title
    updated_description = payload.description or existing_case.description
    updated_entities = payload.entities or existing_case.entities
    updated_evidence = payload.evidence if payload.evidence is not None else existing_case.evidence
    updated_consent = payload.consent_status or existing_case.consent_status

    if payload.entities:
        updated_entities = normalize_entities(updated_entities)

    saved = db.save_case(
        case_id=case_id,
        session_id=existing_case.session_id,
        issue_type=updated_issue_type,
        title=updated_title,
        description=updated_description,
        entities=updated_entities,
        evidence=updated_evidence,
        consent_status=updated_consent
    )
    return saved


@router.delete("/cases/{case_id}", status_code=status.HTTP_200_OK)
def delete_case(
    case_id: str,
    current_session_id: str = Depends(get_current_session)
):
    """Deletes a Case with strict ownership verification."""
    existing_case = db.get_case(case_id)
    if not existing_case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "case_not_found", "message": f"Case '{case_id}' was not found."}
        )
    enforce_case_ownership(existing_case.session_id, current_session_id)
    db.delete_case(case_id=case_id, session_id=current_session_id)
    return {"status": "success", "message": f"Case '{case_id}' has been permanently deleted."}


@router.get("/cases/{case_id}/drafts")
def list_case_drafts(
    case_id: str,
    current_session_id: str = Depends(get_current_session)
):
    """Lists all persisted legal notices and RTI drafts for a case."""
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "case_not_found", "message": f"Case '{case_id}' was not found."}
        )
    enforce_case_ownership(case.session_id, current_session_id)
    return {"case_id": case_id, "drafts": db.list_drafts(case_id)}


@router.post("/cases/{case_id}/drafts")
def save_case_draft(
    case_id: str,
    payload: Dict[str, Any] = Body(...),
    current_session_id: str = Depends(get_current_session)
):
    """Persists or updates a legal draft (notice, rti, efir) for a case."""
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "case_not_found", "message": f"Case '{case_id}' was not found."}
        )
    enforce_case_ownership(case.session_id, current_session_id)
    action_type = str(payload.get("action_type") or "notice")
    draft_id = str(payload.get("draft_id") or f"draft_{action_type}_{case_id}")
    title = str(payload.get("title") or f"{action_type.upper()} Draft")
    content = str(payload.get("content") or "")
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    saved = db.save_draft(
        draft_id=draft_id,
        case_id=case_id,
        action_type=action_type,
        title=title,
        content=content,
        metadata=metadata,
    )
    return saved


ALLOWED_EVIDENCE_EXTENSIONS = {".pdf", ".txt", ".md", ".csv", ".json"}
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024  # 10 MB


def _extract_document_text(raw_bytes: bytes, ext: str) -> str:
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages[:25]).strip()
    return raw_bytes.decode("utf-8", errors="ignore").strip()


@router.post("/cases/{case_id}/evidence/upload", response_model=CaseResponse)
async def upload_case_evidence(
    case_id: str,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    category: str = Form(default="document"),
    current_session_id: str = Depends(get_current_session),
):
    """Uploads PDF/text documentary proof, extracts key legal facts/amounts, and saves to case."""
    existing_case = db.get_case(case_id)
    if not existing_case:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "case_not_found", "message": f"Case '{case_id}' was not found."}
        )
    enforce_case_ownership(existing_case.session_id, current_session_id)

    clean_name = sanitize_filename(file.filename or "evidence.txt")
    _, ext = os.path.splitext(clean_name.lower())
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "unsupported_file_type", "message": f"Allowed types: {', '.join(sorted(ALLOWED_EVIDENCE_EXTENSIONS))}"}
        )

    raw_bytes = await file.read(MAX_EVIDENCE_BYTES + 1)
    if not raw_bytes or len(raw_bytes) > MAX_EVIDENCE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "invalid_file_size", "message": "File must be non-empty and under 10MB."}
        )

    extracted_text = _extract_document_text(raw_bytes, ext)
    entities = existing_case.entities or CaseEntities()
    if extracted_text:
        parsed = normalize_entities(extractor.extract(extracted_text[:15000]))
        merged_facts = list(entities.key_facts)
        for fact in parsed.key_facts:
            if fact not in merged_facts and len(merged_facts) < 30:
                merged_facts.append(fact)
        merged_dates = list(entities.dates)
        for d in parsed.dates:
            if d not in merged_dates and len(merged_dates) < 20:
                merged_dates.append(d)
        entities = entities.model_copy(update={
            "key_facts": merged_facts,
            "dates": merged_dates,
            "amount": entities.amount if entities.amount is not None else parsed.amount,
            "location": entities.location or parsed.location,
            "opposing_party": entities.opposing_party or parsed.opposing_party,
        })

    new_item = EvidenceItem(
        type=category[:50],
        description=(title.strip() if title and title.strip() else f"Uploaded Document: {clean_name}")[:500],
        status="collected",
        source_filename=clean_name,
    )
    updated_evidence = [*existing_case.evidence, new_item]

    return db.save_case(
        case_id=case_id,
        session_id=existing_case.session_id,
        issue_type=existing_case.issue_type,
        title=existing_case.title,
        description=existing_case.description,
        entities=entities,
        evidence=updated_evidence,
        consent_status=existing_case.consent_status,
    )


@router.get("/privacy/export")
def export_privacy_data(current_session_id: str = Depends(get_current_session)):
    """DPDP Act 2023: Exports all cases, drafts, and incidents for the active session."""
    return db.export_session_data(current_session_id)


@router.delete("/privacy/erasure")
def erase_privacy_data(current_session_id: str = Depends(get_current_session)):
    """DPDP Act 2023: Permanently erases all cases, drafts, and incidents for the active session."""
    result = db.erase_session_data(current_session_id)
    return {"status": "erased", **result}

