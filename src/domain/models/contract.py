from dataclasses import dataclass


@dataclass
class Contract:
    id: str
    title: str
    type: str
    reward_uec: float
