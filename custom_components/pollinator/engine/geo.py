"""Geographic helpers: distance, coverage areas and DWD forecast regions."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class Location:
    """A monitored location."""

    latitude: float
    longitude: float
    country_code: str | None = None  # ISO 3166-1 alpha-2, upper case
    postcode: str | None = None
    timezone: str | None = None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def in_cams_europe(lat: float, lon: float) -> bool:
    """Whether a point lies inside the CAMS European air-quality domain."""
    return 30.0 <= lat <= 72.0 and -25.0 <= lon <= 45.0


def in_germany_bbox(lat: float, lon: float) -> bool:
    """Coarse bounding box for Germany."""
    return 47.2 <= lat <= 55.1 and 5.8 <= lon <= 15.1


DWD_REGIONS: dict[int, str] = {
    11: "Schleswig-Holstein und Hamburg – Inseln und Marschen",
    12: "Schleswig-Holstein und Hamburg – Geest",
    20: "Mecklenburg-Vorpommern",
    31: "Niedersachsen und Bremen – Westl. Niedersachsen/Bremen",
    32: "Niedersachsen und Bremen – Östl. Niedersachsen",
    41: "Nordrhein-Westfalen – Rhein.-Westfäl. Tiefland",
    42: "Nordrhein-Westfalen – Ostwestfalen",
    43: "Nordrhein-Westfalen – Mittelgebirge NRW",
    50: "Brandenburg und Berlin",
    61: "Sachsen-Anhalt – Tiefland",
    62: "Sachsen-Anhalt – Harz",
    71: "Thüringen – Tiefland",
    72: "Thüringen – Mittelgebirge",
    81: "Sachsen – Tiefland",
    82: "Sachsen – Mittelgebirge",
    91: "Hessen – Nordhessen und hess. Mittelgebirge",
    92: "Hessen – Rhein-Main",
    101: "Rheinland-Pfalz und Saarland – Rhein, Pfalz, Nahe und Mosel",
    102: "Rheinland-Pfalz und Saarland – Mittelgebirgsbereich",
    103: "Rheinland-Pfalz und Saarland – Saarland",
    111: "Baden-Württemberg – Oberrhein und unteres Neckartal",
    112: "Baden-Württemberg – Hohenlohe/mittlerer Neckar/Oberschwaben",
    113: "Baden-Württemberg – Mittelgebirge",
    121: "Bayern – Allgäu/Oberbayern/Bay. Wald",
    122: "Bayern – Donauniederungen",
    123: "Bayern – nördl. der Donau, o. Bayr. Wald, o. Mainfranken",
    124: "Bayern – Mainfranken",
}

# Anchor towns per DWD forecast (part-)region. Regions without part-regions
# use their region id (20, 50). The nearest anchor decides the default; users
# can override it in the options.
_DWD_ANCHORS: dict[int, list[tuple[float, float]]] = {
    11: [(54.48, 9.05), (54.19, 9.09), (54.90, 8.31), (53.90, 9.14), (54.47, 8.55)],
    12: [
        (53.55, 10.00),
        (54.32, 10.13),
        (53.87, 10.69),
        (54.78, 9.44),
        (54.07, 9.98),
        (54.30, 9.66),
    ],
    20: [
        (54.09, 12.10),
        (53.63, 11.41),
        (53.56, 13.26),
        (54.09, 13.38),
        (54.31, 13.09),
        (53.89, 11.46),
    ],
    31: [
        (53.08, 8.80),
        (53.14, 8.21),
        (52.28, 8.05),
        (53.37, 7.21),
        (53.53, 8.11),
        (52.52, 7.32),
        (53.86, 8.69),
        (53.55, 8.58),
    ],
    32: [
        (52.37, 9.73),
        (52.27, 10.52),
        (52.42, 10.79),
        (53.25, 10.41),
        (52.62, 10.08),
        (51.54, 9.92),
        (52.15, 9.95),
        (52.97, 10.56),
    ],
    41: [
        (50.94, 6.96),
        (51.23, 6.78),
        (51.51, 7.47),
        (51.46, 7.01),
        (51.96, 7.63),
        (51.43, 6.76),
        (50.78, 6.08),
        (50.74, 7.10),
        (51.19, 6.44),
    ],
    42: [(52.02, 8.53), (51.72, 8.75), (52.29, 8.92), (51.94, 8.88), (51.91, 8.38)],
    43: [
        (50.87, 8.02),
        (51.40, 8.06),
        (51.19, 8.53),
        (51.22, 7.63),
        (51.03, 7.85),
        (50.53, 6.47),
    ],
    50: [
        (52.52, 13.40),
        (52.39, 13.06),
        (51.76, 14.33),
        (52.34, 14.55),
        (52.41, 12.53),
        (52.83, 13.82),
        (53.00, 11.75),
    ],
    61: [
        (52.13, 11.63),
        (51.48, 11.97),
        (51.84, 12.24),
        (52.60, 11.86),
        (51.87, 12.65),
    ],
    62: [(51.83, 10.78), (51.80, 10.62), (51.75, 11.04)],
    71: [
        (50.98, 11.03),
        (50.98, 11.33),
        (50.93, 11.59),
        (50.88, 12.08),
        (51.50, 10.79),
        (50.95, 10.70),
        (51.21, 10.45),
    ],
    72: [
        (50.61, 10.69),
        (50.70, 10.73),
        (50.68, 10.92),
        (50.36, 11.17),
        (50.65, 11.36),
    ],
    81: [
        (51.34, 12.37),
        (51.05, 13.74),
        (51.56, 13.00),
        (51.18, 14.42),
        (51.15, 14.99),
        (51.31, 13.29),
    ],
    82: [
        (50.83, 12.92),
        (50.50, 12.13),
        (50.72, 12.50),
        (50.58, 13.00),
        (50.43, 12.95),
        (50.91, 13.34),
    ],
    91: [
        (51.31, 9.48),
        (50.55, 9.68),
        (50.81, 8.77),
        (50.58, 8.68),
        (50.87, 9.71),
        (50.50, 9.94),
    ],
    92: [
        (50.11, 8.68),
        (49.87, 8.65),
        (50.08, 8.24),
        (50.10, 8.77),
        (50.13, 8.92),
        (49.99, 8.41),
        (49.68, 8.62),
    ],
    101: [
        (50.00, 8.27),
        (49.48, 8.44),
        (50.36, 7.59),
        (49.75, 6.64),
        (49.84, 7.87),
        (49.35, 8.14),
        (49.20, 8.12),
        (49.63, 8.36),
        (49.32, 8.43),
    ],
    102: [
        (49.44, 7.77),
        (49.20, 7.60),
        (49.71, 7.31),
        (50.20, 6.83),
        (50.44, 7.83),
        (49.97, 6.53),
        (49.98, 7.52),
        (50.69, 7.65),
    ],
    103: [
        (49.24, 6.99),
        (49.31, 6.75),
        (49.35, 7.18),
        (49.33, 7.34),
        (49.47, 7.17),
        (49.44, 6.64),
    ],
    111: [
        (47.99, 7.85),
        (49.01, 8.40),
        (49.49, 8.47),
        (49.40, 8.69),
        (48.47, 7.94),
        (48.76, 8.24),
        (47.61, 7.66),
        (49.12, 8.60),
        (48.86, 8.20),
        (48.34, 7.87),
        (48.12, 7.85),
    ],
    112: [
        (48.78, 9.18),
        (48.40, 9.99),
        (47.78, 9.61),
        (49.14, 9.22),
        (49.11, 9.74),
        (48.89, 9.19),
        (48.74, 9.31),
        (48.10, 9.79),
        (47.65, 9.48),
        (47.66, 9.18),
        (48.52, 9.06),
    ],
    113: [
        (48.46, 8.41),
        (48.06, 8.46),
        (47.87, 8.00),
        (47.90, 8.15),
        (48.21, 9.02),
        (48.84, 10.09),
        (48.68, 10.15),
        (48.71, 8.74),
        (48.09, 9.22),
        (47.98, 8.82),
        (49.35, 9.15),
        (49.52, 9.32),
    ],
    121: [
        (48.14, 11.58),
        (47.86, 12.12),
        (47.73, 10.31),
        (47.49, 11.10),
        (49.02, 13.23),
        (47.87, 12.64),
        (47.98, 10.18),
        (47.76, 11.56),
        (47.88, 10.62),
        (47.84, 11.14),
    ],
    122: [
        (49.01, 12.10),
        (48.77, 11.43),
        (48.88, 12.57),
        (48.84, 12.96),
        (48.72, 10.78),
        (48.58, 10.49),
    ],
    123: [
        (49.45, 11.08),
        (49.44, 11.86),
        (49.68, 12.16),
        (49.94, 11.58),
        (50.31, 11.92),
        (49.89, 10.89),
        (50.26, 10.96),
        (49.60, 11.00),
        (49.30, 10.57),
        (49.22, 12.66),
    ],
    124: [
        (49.79, 9.95),
        (50.05, 10.23),
        (49.98, 9.15),
        (49.74, 10.16),
        (50.20, 10.08),
        (49.70, 9.26),
    ],
}


def nearest_dwd_region(lat: float, lon: float) -> int:
    """Return the DWD forecast (part-)region id closest to a point."""
    best_id, best_dist = 50, math.inf
    for region_id, anchors in _DWD_ANCHORS.items():
        for alat, alon in anchors:
            dist = haversine_km(lat, lon, alat, alon)
            if dist < best_dist:
                best_id, best_dist = region_id, dist
    return best_id
