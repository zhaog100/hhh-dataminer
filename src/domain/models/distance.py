from dataclasses import dataclass


@dataclass
class Distance:
    from_id: str
    to_id: str
    distance: int
    travel_type: str = "quantum"
