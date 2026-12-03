import random
from datetime import date, timedelta

HOLDERS = ["Northwind Records", "Blue Harbor Music", "Paper Kite Publishing"]
TITLES = ["Midnight Lantern", "Salt and Static", "Glass Orchard", "Neon Tide", "Paper Moons", "Slow Thunder"]
BRANDS = ["Brightleaf Coffee Co.", "Zephyr Sneakers", "Hollow Pine Outdoors", "Quill Fitness",
          "Marlow Home Goods", "Sunday Table Foods", "Orbit Mobile", "Cobalt Skincare"]
PLATFORMS = ["Instagram", "TikTok", "YouTube"]
PLATFORM_MULT = {"Instagram": 1.0, "TikTok": 1.3, "YouTube": 1.6}


def make_cases(n=24, seed=7):
    """Fully synthetic cases. Every name, URL and address is invented."""
    r = random.Random(seed)
    cases = []
    for i in range(n):
        views = r.choice([4_000, 12_000, 38_000, 95_000, 240_000, 610_000, 1_400_000])
        platform = r.choice(PLATFORMS)
        brand = BRANDS[i % len(BRANDS)]
        slug = brand.lower().split()[0]
        seen = date(2026, 9, 1) + timedelta(days=r.randint(0, 80))
        fee = int(round(views * 0.006 * PLATFORM_MULT[platform], -1))
        cases.append(dict(
            case_id=f"TC-{1001 + i}", holder=r.choice(HOLDERS), title=r.choice(TITLES),
            infringer=brand, platform=platform,
            url=f"https://example.com/{platform.lower()}/{slug}/ad-{r.randint(1000, 9999)}",
            first_seen=seen.isoformat(), views=views, fee=fee,
            contact=f"legal@{slug}.example.com", contact_verified=r.random() < 0.7,
            evidence=round(r.uniform(0.5, 1.0), 2)))
    return cases
