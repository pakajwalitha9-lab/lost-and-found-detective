from datetime import datetime, timezone
from typing import Dict, List
from app.models import ItemRecord


class InMemoryStore:
    def __init__(self) -> None:
        self.items: Dict[str, ItemRecord] = {}
        self.matches: List[dict] = []
        self.notifications: List[dict] = []
        self._seed_demo_data()

    def _seed_demo_data(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        sample_items = [
            ItemRecord(
                id="item-lost-1",
                item_type="lost",
                title="Black Dell 65W Laptop Charger",
                description="Lost near Computer Lab 2. Has a small white sticker near the plug.",
                location="Computer Lab 2, Main Block",
                event_timestamp="2026-12-10T09:30",
                secret_detail="White 'CS' sticker near the USB-C tip",
                extracted_tags=["charger", "dell", "black", "laptop"],
                created_at=now,
            ),
            ItemRecord(
                id="item-found-1",
                item_type="found",
                title="Black Dell Charger Found on Bench",
                description="Found on back bench outside Lab 2 around morning break.",
                location="Outside Computer Lab 2",
                event_timestamp="2026-12-10T10:15",
                secret_detail="Has a tiny white 'CS' sticker right above the tip",
                extracted_tags=["charger", "dell", "black", "sticker"],
                created_at=now,
            ),
            ItemRecord(
                id="item-lost-2",
                item_type="lost",
                title="Navy Blue Insulated Water Bottle",
                description="750ml bottle with a scratched bottom ring, left in library.",
                location="Central Library - 1st Floor",
                event_timestamp="2026-12-10T08:45",
                secret_detail="Initials 'PJ' scratched under the base",
                extracted_tags=["bottle", "blue", "library"],
                created_at=now,
            ),
        ]
        for item in sample_items:
            self.items[item.id] = item

        self.notifications.append(
            {
                "id": "notif-seed-1",
                "message": "System ready: Autonomous Lost & Found Detective agent active.",
                "created_at": now,
            }
        )

    def add_notification(self, message: str) -> None:
        self.notifications.insert(
            0,
            {
                "id": f"notif-{len(self.notifications) + 1}",
                "message": message,
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )


store = InMemoryStore()