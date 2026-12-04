from math import asin, cos, radians, sin, sqrt
import re


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


# Simplified Tamil Nadu boundary polygon (lat, lon) tracing state borders and coast.
_TN_POLYGON: tuple[tuple[float, float], ...] = (
    (13.58, 80.38),
    (13.54, 80.05),
    (13.34, 79.58),
    (13.12, 78.78),
    (12.95, 78.58),
    (12.84, 77.78),
    (12.68, 77.72),
    (12.12, 77.75),
    (11.82, 76.98),
    (11.68, 76.22),
    (11.42, 76.32),
    (11.10, 76.70),
    (10.80, 76.82),
    (10.45, 76.80),
    (10.12, 77.15),
    (9.68, 77.12),
    (9.00, 77.15),
    (8.35, 77.08),
    (8.05, 77.55),
    (8.49, 78.18),
    (8.80, 78.22),
    (9.29, 79.42),
    (10.28, 79.92),
    (10.77, 79.90),
    (11.93, 79.90),
    (12.62, 80.24),
    (13.08, 80.35),
)

_TN_DISTRICTS: frozenset[str] = frozenset({
    "ariyalur", "chengalpattu", "chennai", "coimbatore", "cuddalore", "dharmapuri",
    "dindigul", "erode", "kallakurichi", "kancheepuram", "kanchipuram", "kanyakumari",
    "kanniyakumari", "karur", "krishnagiri", "madurai", "mayiladuthurai", "nagapattinam",
    "namakkal", "nilgiris", "the nilgiris", "perambalur", "pudukkottai", "ramanathapuram",
    "ranipet", "salem", "sivaganga", "sivagangai", "tenkasi", "thanjavur", "theni",
    "thoothukudi", "tuticorin", "tiruchirappalli", "trichy", "tirunelveli", "tirupattur",
    "tiruppur", "tiruvallur", "thiruvallur", "tiruvannamalai", "tiruvarur", "thiruvarur",
    "vellore", "viluppuram", "villupuram", "virudhunagar",
})


def _point_in_polygon(lat: float, lon: float, poly: tuple[tuple[float, float], ...]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def is_in_tamil_nadu(
    lat: float | None = None,
    lon: float | None = None,
    state: str | None = None,
    district: str | None = None,
) -> bool | None:
    """Verify whether coordinates / address fall within Tamil Nadu."""
    if state and state.strip():
        norm_state = re.sub(r"\s+", " ", state.strip().lower())
        if norm_state in {"tamil nadu", "tamilnadu", "tn", "தமிழ்நாடு"}:
            # If coordinates are also given, verify coordinates are not clearly outside India/TN.
            if lat is not None and lon is not None:
                return _point_in_polygon(lat, lon, _TN_POLYGON)
            return True
        return False
    if lat is not None and lon is not None:
        return _point_in_polygon(lat, lon, _TN_POLYGON)
    if district and district.strip():
        norm_dist = re.sub(r"\s+district$", "", district.strip().lower())
        return norm_dist in _TN_DISTRICTS
    return None

