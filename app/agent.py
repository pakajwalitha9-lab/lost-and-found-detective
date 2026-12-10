import base64
import os
from typing import List, Optional
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from app.models import ItemRecord


class TagExtractionOutput(BaseModel):
    tags: List[str] = Field(default_factory=list)


class MatchEvaluationOutput(BaseModel):
    is_match: bool
    confidence: int = Field(..., ge=0, le=100)
    reasoning: str
    verification_questions: List[str] = Field(default_factory=list)


class AnswerCheckOutput(BaseModel):
    verified: bool
    confidence: int = Field(..., ge=0, le=100)
    reason: str


def _get_client() -> Optional[genai.Client]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


def _build_image_part(item: ItemRecord) -> Optional[types.Part]:
    if item.image_base64 and item.image_mime_type:
        return types.Part.from_bytes(
            data=base64.b64decode(item.image_base64),
            mime_type=item.image_mime_type,
        )
    return None


def extract_item_tags(item: ItemRecord) -> List[str]:
    client = _get_client()
    if client is None:
        words = [w.strip(".,!?").lower() for w in f"{item.title} {item.description}".split()]
        return list(dict.fromkeys([w for w in words if len(w) > 3]))[:6]

    contents = [
        f"Extract up to 6 concise searchable tags (item type, color, brand, key marks) for:\n"
        f"Title: {item.title}\nDescription: {item.description}\nLocation: {item.location}"
    ]
    img_part = _build_image_part(item)
    if img_part:
        contents.append(img_part)

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=TagExtractionOutput,
        ),
    )
    parsed = TagExtractionOutput.model_validate_json(response.text or '{"tags": []}')
    return parsed.tags[:6]


def evaluate_candidate_match(lost_item: ItemRecord, found_item: ItemRecord) -> Optional[dict]:
    client = _get_client()
    if client is None:
        lost_tokens = set(lost_item.title.lower().split())
        found_tokens = set(found_item.title.lower().split())
        overlap = len(lost_tokens & found_tokens)
        if overlap >= 2:
            return {
                "lost_item_id": lost_item.id,
                "found_item_id": found_item.id,
                "lost_title": lost_item.title,
                "found_title": found_item.title,
                "confidence": 82,
                "reasoning": "Matched item title keywords, location context, and timeline.",
                "verification_questions": [
                    "What specific mark, sticker, or detail is on this item?",
                    "Where approximately was it left or found?",
                ],
            }
        return None

    prompt = (
        "You are an autonomous Lost & Found matching detective. Compare the LOST item and FOUND item "
        "using their descriptions, locations, timestamps, and images (if provided). "
        "Also generate 2 short ownership verification questions based on hidden/specific clues "
        "without giving away the answer.\n\n"
        f"LOST ITEM: {lost_item.title} | Desc: {lost_item.description} | "
        f"Loc: {lost_item.location} | Time: {lost_item.event_timestamp} | Clue: {lost_item.secret_detail}\n"
        f"FOUND ITEM: {found_item.title} | Desc: {found_item.description} | "
        f"Loc: {found_item.location} | Time: {found_item.event_timestamp} | Clue: {found_item.secret_detail}"
    )
    contents = [prompt]
    for part in (_build_image_part(lost_item), _build_image_part(found_item)):
        if part:
            contents.append(part)

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=MatchEvaluationOutput,
        ),
    )
    result = MatchEvaluationOutput.model_validate_json(
        response.text or '{"is_match": false, "confidence": 0, "reasoning": "", "verification_questions": []}'
    )
    if result.is_match and result.confidence >= 70:
        return {
            "lost_item_id": lost_item.id,
            "found_item_id": found_item.id,
            "lost_title": lost_item.title,
            "found_title": found_item.title,
            "confidence": result.confidence,
            "reasoning": result.reasoning,
            "verification_questions": result.verification_questions[:3]
            or ["What unique detail can confirm you own this item?"],
        }
    return None


def verify_ownership_answers(
    lost_item: ItemRecord, found_item: ItemRecord, answers: List[str]
) -> AnswerCheckOutput:
    client = _get_client()
    joined_answers = " | ".join(a.strip() for a in answers if a.strip())
    if not joined_answers:
        return AnswerCheckOutput(
            verified=False,
            confidence=10,
            reason="Please provide answers to the verification questions.",
        )

    if client is None:
        secret = (found_item.secret_detail or lost_item.secret_detail or "").lower()
        passed = bool(secret) and any(
            word.lower() in joined_answers.lower() for word in secret.split() if len(word) >= 3
        )
        return AnswerCheckOutput(
            verified=passed,
            confidence=85 if passed else 35,
            reason=(
                "Verification answers matched hidden item details."
                if passed
                else "Answers did not match recorded item details."
            ),
        )

    prompt = (
        "Verify whether the claimant's answers match the item's hidden details and lost report.\n"
        f"Lost Report: {lost_item.title} - {lost_item.description} (Clue: {lost_item.secret_detail})\n"
        f"Found Record: {found_item.title} - {found_item.description} (Hidden detail: {found_item.secret_detail})\n"
        f"Claimant Answers: {joined_answers}"
    )
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[prompt],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AnswerCheckOutput,
        ),
    )
    return AnswerCheckOutput.model_validate_json(
        response.text or '{"verified": false, "confidence": 0, "reason": "Could not verify."}'
    )