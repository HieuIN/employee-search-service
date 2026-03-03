from __future__ import annotations

ORG_COLUMN_CONFIG: dict[int, list[str]] = {
    
    1: ["initials", "first_name", "last_name", "contact_info", "department", "position", "location", "status"],
   
    2: ["initials", "first_name", "last_name", "department", "position", "location", "status"],
}


ALLOWED_COLUMNS = {
    "id",
    "first_name",
    "last_name",
    "contact_info",  
    "department",
    "position",
    "location",
    "status",
    "company",
    "initials",      
}

DEFAULT_COLUMNS = ["initials", "first_name", "last_name", "department", "position", "location", "status"]