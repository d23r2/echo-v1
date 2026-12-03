from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import atlas as atlas_store
from app import memory_conflicts, schemas
from app.db import get_db
from app.models import AtlasEntry, MemoryExtractionLog
from app.services import scientific_research

router = APIRouter(prefix="/api/atlas", tags=["atlas"])


def _research_call(function, *args):
    import httpx

    try:
        return function(*args)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError:
        raise HTTPException(status_code=422, detail="Research validation failed; check record, citation, review or artifact integrity") from None
    except (OSError, httpx.HTTPError, KeyError, TypeError):
        # No local paths, source bodies, credentials or private records in errors.
        raise HTTPException(status_code=422, detail="Research source unavailable or incomplete; existing data retained") from None


@router.post("/research/cases")
def create_research_case(payload: schemas.ResearchCaseCreate, db: Session = Depends(get_db)):
    return _research_call(scientific_research.create_case, db, payload)


@router.get("/research/cases/{case_id}")
def research_dossier(case_id: str, db: Session = Depends(get_db)):
    return _research_call(scientific_research.dossier, db, case_id)


@router.post("/research/cases/{case_id}/sources")
def research_source(case_id: str, payload: schemas.ResearchSourceCreate, db: Session = Depends(get_db)):
    return _research_call(scientific_research.add_source, db, case_id, payload)


@router.post("/research/cases/{case_id}/discover")
def research_discovery(case_id: str, payload: schemas.ResearchDiscoveryRequest, db: Session = Depends(get_db)):
    return _research_call(scientific_research.discover, db, case_id, payload)


@router.post("/research/cases/{case_id}/evidence")
def research_evidence(case_id: str, payload: schemas.ResearchEvidenceCreate, db: Session = Depends(get_db)):
    return _research_call(scientific_research.add_evidence, db, case_id, payload)


@router.post("/research/cases/{case_id}/judgments")
def research_judgment(case_id: str, payload: schemas.ResearchJudgmentCreate, db: Session = Depends(get_db)):
    return _research_call(scientific_research.add_judgment, db, case_id, payload)


@router.post("/research/cases/{case_id}/reviews")
def research_review(case_id: str, payload: schemas.ResearchReviewCreate, db: Session = Depends(get_db)):
    return _research_call(scientific_research.add_review, db, case_id, payload)


@router.post("/research/cases/{case_id}/verify")
def verify_research(case_id: str, confirmed: bool = Query(False), db: Session = Depends(get_db)):
    return _research_call(scientific_research.verify, db, case_id, confirmed)


def _get_entry_or_404(db: Session, entry_id: str) -> AtlasEntry:
    entry = db.get(AtlasEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Atlas entry not found")
    return entry


@router.get("", response_model=list[schemas.AtlasEntryOut])
def list_entries(memory_type: str | None = Query(None), db: Session = Depends(get_db)):
    return atlas_store.list_entries(db, memory_type=memory_type)


@router.get("/diagnostics", response_model=list[schemas.MemoryExtractionLogOut])
def list_memory_diagnostics(limit: int = Query(50, le=200), db: Session = Depends(get_db)):
    """Recent memory-extraction outcomes — why Atlas is or isn't remembering
    things — see app/routers/chat.py's _log_memory_diagnostic()."""
    return (
        db.query(MemoryExtractionLog)
        .order_by(MemoryExtractionLog.created_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/conflicts", response_model=dict[str, list[str]])
def list_conflicts(db: Session = Depends(get_db)):
    """Entry id -> conflicting entry ids, computed pairwise across the whole
    Atlas using the same local word/tag-overlap heuristic as memory-candidate
    conflict detection (see app/memory_conflicts.py)."""
    return memory_conflicts.find_all_conflicts(db)


@router.get("/search", response_model=list[schemas.AtlasSearchResult])
def search_entries(q: str = Query(..., min_length=1), top_k: int = 5, db: Session = Depends(get_db)):
    results = atlas_store.search(db, q, top_k=top_k)
    return [
        schemas.AtlasSearchResult(**schemas.AtlasEntryOut.model_validate(entry).model_dump(), distance=distance)
        for entry, distance in results
    ]


@router.post("", response_model=schemas.AtlasEntryOut)
def create_entry(payload: schemas.AtlasEntryCreate, db: Session = Depends(get_db)):
    return atlas_store.create_entry(db, payload)


@router.patch("/{entry_id}", response_model=schemas.AtlasEntryOut)
def update_entry(entry_id: str, payload: schemas.AtlasEntryUpdate, db: Session = Depends(get_db)):
    entry = _get_entry_or_404(db, entry_id)
    return atlas_store.update_entry(db, entry, payload)


@router.delete("/{entry_id}", status_code=204)
def delete_entry(entry_id: str, db: Session = Depends(get_db)):
    entry = _get_entry_or_404(db, entry_id)
    atlas_store.delete_entry(db, entry)


@router.post("/merge", response_model=schemas.AtlasEntryOut)
def merge_entries(payload: schemas.AtlasMergeRequest, db: Session = Depends(get_db)):
    if payload.keep_id == payload.remove_id:
        raise HTTPException(status_code=400, detail="Cannot merge an entry with itself")
    keep = _get_entry_or_404(db, payload.keep_id)
    remove = _get_entry_or_404(db, payload.remove_id)
    return atlas_store.merge_entries(db, keep, remove, payload.merged_content)
