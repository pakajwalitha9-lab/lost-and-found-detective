from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_homepage_accessibility_markers() -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    assert 'aria-live="polite"' in resp.text
    assert "<main>" in resp.text


def test_create_item_and_reject_invalid_type() -> None:
    bad = client.post(
        "/api/items",
        data={
            "item_type": "invalid",
            "title": "Test Item",
            "description": "Test description",
            "location": "Lab 1",
            "event_timestamp": "2026-12-10T10:00",
            "contact_info": "test@example.com",
        },
    )
    assert bad.status_code == 400

    ok = client.post(
        "/api/items",
        data={
            "item_type": "lost",
            "title": "Black Dell Charger",
            "description": "Black Dell laptop charger with white sticker",
            "location": "Computer Lab 2",
            "event_timestamp": "2026-12-10T09:40",
            "contact_info": "owner@example.com",
            "secret_detail": "CS sticker",
        },
    )
    assert ok.status_code == 201
    assert "id" in ok.json()


def test_verification_blocks_wrong_answer_and_allows_right_answer() -> None:
    wrong = client.post(
        "/api/verify",
        json={
            "lost_item_id": "item-lost-1",
            "found_item_id": "item-found-1",
            "answers": ["completely random wrong detail"],
        },
    )
    assert wrong.status_code == 200
    assert wrong.json()["verified"] is False
    assert wrong.json()["recovery_contact"] is None

    right = client.post(
        "/api/verify",
        json={
            "lost_item_id": "item-lost-1",
            "found_item_id": "item-found-1",
            "answers": ["It has a small white CS sticker near the tip"],
        },
    )
    assert right.status_code == 200
    assert right.json()["verified"] is True
    assert right.json()["recovery_contact"] is not None
