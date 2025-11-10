from fastapi import APIRouter
from pydantic import BaseModel

from core import memory_maintainer as mem

router = APIRouter(prefix="/memory", tags=["Memory"])


class MemoryEntry(BaseModel):
    text: str
    source: str = "api"
    metadata: dict = {}


@router.post("/add")
def add_entry(entry: MemoryEntry):
    entry_id = mem.add_entry(entry.text, entry.source, entry.metadata)
    return {"status": "ok", "id": entry_id}


@router.get("/search")
def search(query: str, limit: int = 5):
    return mem.search_text(query, limit)


@router.get("/semantic")
def semantic(query: str, limit: int = 5):
    return mem.semantic_search(query, limit)


@router.post("/reindex")
def reindex():
    count = mem.build_faiss_index()
    return {"status": "ok", "indexed": count}
