from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ItemCreate(BaseModel):
    item_type: Literal["lost", "found"]
    title: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=5, max_length=1000)
    location: str = Field(..., min_length=2, max_length=150)
    event_timestamp: str = Field(..., min_length=4, max_length=60)
    contact_info: str = Field(..., min_length=4, max_length=120)
    secret_detail: str = Field(
        default="",
        max_length=300,
        description="Hidden detail known to the owner/finder for verification",
    )


class ItemRecord(BaseModel):
    id: str
    item_type: Literal["lost", "found"]
    title: str
    description: str
    location: str
    event_timestamp: str
    secret_detail: str = ""
    image_base64: Optional[str] = None
    image_mime_type: Optional[str] = None
    extracted_tags: List[str] = []
    created_at: str


class VerificationRequest(BaseModel):
    lost_item_id: str
    found_item_id: str
    answers: List[str] = Field(..., min_length=1)


class VerificationResult(BaseModel):
    verified: bool
    confidence: int = Field(..., ge=0, le=100)
    reason: str
    recovery_contact: Optional[str] = None
    handoff_code: Optional[str] = None
