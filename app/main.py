import base64
import hashlib
import os
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from app.agent import evaluate_candidate_match, extract_item_tags, verify_ownership_answers
from app.database import store
from app.models import ItemRecord, VerificationRequest, VerificationResult

MAX_IMAGE_BYTES = 2 * 1024 * 1024
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}

app = FastAPI(title="The Lost & Found Detective", version="1.0.0")
_contact_vault: dict[str, str] = {}


def _run_autonomous_matching(new_item: ItemRecord) -> None:
    opposite_type = "found" if new_item.item_type == "lost" else "lost"
    for candidate in store.items.values():
        if candidate.item_type != opposite_type:
            continue
        lost_item = new_item if new_item.item_type == "lost" else candidate
        found_item = candidate if new_item.item_type == "lost" else new_item
        match = evaluate_candidate_match(lost_item, found_item)
        if match:
            exists = any(
                m["lost_item_id"] == match["lost_item_id"] and m["found_item_id"] == match["found_item_id"]
                for m in store.matches
            )
            if not exists:
                store.matches.append(match)
                store.add_notification(
                    f"Autonomous match ({match['confidence']}%): '{match['lost_title']}' <-> '{match['found_title']}'."
                )


@app.get("/health")
def health_check() -> dict:
    return {"status": "ok", "gemini_configured": bool(os.environ.get("GEMINI_API_KEY"))}


@app.get("/api/state")
def get_state() -> dict:
    safe_items = [
        {k: v for k, v in item.model_dump().items() if k != "secret_detail"}
        for item in store.items.values()
    ]
    return {
        "items": safe_items,
        "matches": store.matches,
        "notifications": store.notifications[:10],
    }


@app.post("/api/items", status_code=201)
async def create_item(
    item_type: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    event_timestamp: str = Form(...),
    contact_info: str = Form(...),
    secret_detail: str = Form(""),
    image: Optional[UploadFile] = File(default=None),
) -> dict:
    if item_type not in {"lost", "found"}:
        raise HTTPException(status_code=400, detail="item_type must be 'lost' or 'found'")

    img_b64 = None
    img_mime = None
    if image and image.filename:
        if image.content_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WEBP images are allowed.")
        raw_bytes = await image.read()
        if len(raw_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=400, detail="Image must be under 2 MB.")
        img_b64 = base64.b64encode(raw_bytes).decode("utf-8")
        img_mime = image.content_type

    item_id = f"item-{len(store.items) + 1}"
    record = ItemRecord(
        id=item_id,
        item_type=item_type,  # type: ignore[arg-type]
        title=title.strip(),
        description=description.strip(),
        location=location.strip(),
        event_timestamp=event_timestamp.strip(),
        secret_detail=secret_detail.strip(),
        image_base64=img_b64,
        image_mime_type=img_mime,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    record.extracted_tags = extract_item_tags(record)
    store.items[item_id] = record
    _contact_vault[item_id] = contact_info.strip()
    _run_autonomous_matching(record)

    return {"id": item_id, "extracted_tags": record.extracted_tags, "matches": store.matches}


@app.post("/api/verify", response_model=VerificationResult)
def verify_match(req: VerificationRequest) -> VerificationResult:
    lost_item = store.items.get(req.lost_item_id)
    found_item = store.items.get(req.found_item_id)
    if not lost_item or not found_item:
        raise HTTPException(status_code=404, detail="Referenced item not found.")

    check = verify_ownership_answers(lost_item, found_item, req.answers)
    if not check.verified:
        return VerificationResult(
            verified=False,
            confidence=check.confidence,
            reason=check.reason,
        )

    handoff_code = hashlib.sha256(f"{lost_item.id}:{found_item.id}".encode()).hexdigest()[:8].upper()
    store.add_notification(
        f"Ownership verified for '{lost_item.title}'. Recovery code {handoff_code} unlocked."
    )
    return VerificationResult(
        verified=True,
        confidence=check.confidence,
        reason=check.reason,
        recovery_contact=_contact_vault.get(found_item.id, "Campus Security Desk"),
        handoff_code=handoff_code,
    )


@app.get("/", response_class=HTMLResponse)
def homepage() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>The Lost &amp; Found Detective</title>
  <style>
    :root { --bg: #f8fafc; --card: #ffffff; --ink: #0f172a; --muted: #475569; --accent: #1d4ed8; --border: #cbd5e1; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--ink); line-height: 1.5; }
    header { background: var(--ink); color: #ffffff; padding: 1.25rem 1.5rem; }
    main { max-width: 1080px; margin: 1.5rem auto; padding: 0 1rem; display: grid; gap: 1.5rem; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
    section, article { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 1.25rem; }
    label { display: block; font-weight: 600; margin-top: 0.75rem; }
    input, select, textarea, button { width: 100%; padding: 0.6rem; margin-top: 0.25rem; border-radius: 6px; border: 1px solid #64748b; font-size: 1rem; }
    button { background: var(--accent); color: #ffffff; border: none; font-weight: 600; cursor: pointer; margin-top: 1rem; }
    button:hover, button:focus-visible { background: #1e40af; outline: 3px solid #93c5fd; }
    .tag { display: inline-block; background: #e2e8f0; color: var(--ink); padding: 0.15rem 0.5rem; border-radius: 999px; font-size: 0.8rem; margin: 0.15rem; }
    .status-banner { background: #eff6ff; border-left: 4px solid var(--accent); padding: 0.75rem; margin-bottom: 1rem; }
  </style>
</head>
<body>
  <header>
    <h1>The Lost &amp; Found Detective</h1>
    <p>Agentic multimodal matching, ownership verification, and recovery workflow</p>
  </header>
  <main>
    <section aria-labelledby="form-heading">
      <h2 id="form-heading">Report Lost or Found Item</h2>
      <div id="status-live" class="status-banner" role="status" aria-live="polite">Ready to scan items.</div>
      <form id="item-form">
        <label for="item_type">Report Type</label>
        <select id="item_type" name="item_type" required>
          <option value="lost">Lost Item</option>
          <option value="found">Found Item</option>
        </select>

        <label for="title">Item Title</label>
        <input id="title" name="title" type="text" required placeholder="e.g., Black Dell 65W Laptop Charger" />

        <label for="description">Description &amp; Distinguishing Marks</label>
        <textarea id="description" name="description" rows="3" required placeholder="Color, brand, stickers, scratches..."></textarea>

        <label for="location">Location</label>
        <input id="location" name="location" type="text" required placeholder="e.g., Computer Lab 2" />

        <label for="event_timestamp">Date &amp; Time</label>
        <input id="event_timestamp" name="event_timestamp" type="datetime-local" value="2026-12-10T10:30" required />

        <label for="secret_detail">Hidden Verification Clue (for owner check)</label>
        <input id="secret_detail" name="secret_detail" type="text" placeholder="e.g., Small sticker near cable tip" />

        <label for="contact_info">Contact Info (revealed only after verification)</label>
        <input id="contact_info" name="contact_info" type="text" required placeholder="e.g., student@example.com" />

        <label for="image">Item Photo (JPEG/PNG/WEBP, max 2 MB)</label>
        <input id="image" name="image" type="file" accept="image/jpeg,image/png,image/webp" />

        <button type="submit">Submit &amp; Run Agent Match</button>
      </form>
    </section>

    <div>
      <section aria-labelledby="matches-heading">
        <h2 id="matches-heading">Autonomous Matches &amp; Verification</h2>
        <div id="matches-list"></div>
        <div id="verify-result" role="status" aria-live="polite"></div>
      </section>

      <section aria-labelledby="notif-heading" style="margin-top: 1.5rem;">
        <h2 id="notif-heading">Notifications &amp; Logged Items</h2>
        <ul id="notifications-list"></ul>
        <div id="items-list"></div>
      </section>
    </div>
  </main>

  <script>
    async function refreshState() {
      const res = await fetch('/api/state');
      const data = await res.json();

      const notifEl = document.getElementById('notifications-list');
      notifEl.innerHTML = data.notifications.map(n => `<li>${n.message}</li>`).join('');

      const matchesEl = document.getElementById('matches-list');
      if (!data.matches.length) {
        matchesEl.innerHTML = '<p>No matches above threshold yet. Submit an item to trigger the agent.</p>';
      } else {
        matchesEl.innerHTML = data.matches.map((m, idx) => `
          <article style="margin-bottom: 1rem;">
            <h3>Match #${idx + 1}: ${m.lost_title} ↔ ${m.found_title} (${m.confidence}%)</h3>
            <p>${m.reasoning}</p>
            <p><strong>Verification Question:</strong> ${m.verification_questions[0]}</p>
            <label for="ans-${idx}">Your Verification Answer</label>
            <input id="ans-${idx}" type="text" placeholder="Enter hidden detail to verify ownership" />
            <button type="button" onclick="verifyOwnership('${m.lost_item_id}', '${m.found_item_id}', 'ans-${idx}')">Verify Ownership</button>
          </article>
        `).join('');
      }

      const itemsEl = document.getElementById('items-list');
      itemsEl.innerHTML = '<h3>Recent Items</h3>' + data.items.map(it => `
        <article style="margin-bottom: 0.75rem;">
          <strong>[${it.item_type.toUpperCase()}] ${it.title}</strong> — ${it.location}<br />
          <span>${it.description}</span><br />
          ${it.extracted_tags.map(t => `<span class="tag">${t}</span>`).join('')}
        </article>
      `).join('');
    }

    async function verifyOwnership(lostId, foundId, inputId) {
      const answer = document.getElementById(inputId).value;
      const res = await fetch('/api/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lost_item_id: lostId, found_item_id: foundId, answers: [answer] })
      });
      const out = await res.json();
      const box = document.getElementById('verify-result');
      if (out.verified) {
        box.innerHTML = `<div class="status-banner"><strong>Verified!</strong> ${out.reason}<br/>Handoff Code: <strong>${out.handoff_code}</strong> | Contact: <strong>${out.recovery_contact}</strong></div>`;
      } else {
        box.innerHTML = `<div class="status-banner"><strong>Not Verified:</strong> ${out.reason}</div>`;
      }
      refreshState();
    }

    document.getElementById('item-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const statusEl = document.getElementById('status-live');
      statusEl.textContent = 'Analyzing item and checking candidate matches...';
      const formData = new FormData(e.target);
      const res = await fetch('/api/items', { method: 'POST', body: formData });
      const data = await res.json();
      if (!res.ok) {
        statusEl.textContent = data.detail || 'Submission failed.';
        return;
      }
      statusEl.textContent = `Logged item (${data.id}). Tags: ${data.extracted_tags.join(', ')}`;
      e.target.reset();
      refreshState();
    });

    refreshState();
  </script>
</body>
</html>"""