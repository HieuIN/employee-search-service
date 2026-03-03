from __future__ import annotations
from typing import Any, Dict, List
from pydantic import BaseModel, Field

class SearchResponse(BaseModel):
    page: int
    page_size: int
    total: int
    items: List[Dict[str, Any]] = Field(default_factory=list)