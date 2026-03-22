from dataclasses import dataclass, field


@dataclass
class HaulingOrder:
    commodity_name: str = ""
    scu: int = 0
    box_size_scu: int = 0
    pickup_location_name: str = ""
    delivery_location_name: str = ""


@dataclass
class Contract:
    id: str = ""
    title: str = ""
    type: str = ""
    description: str = ""
    faction: str = ""
    reward_uec: float = 0.0
    collateral_uec: float = 0.0
    hauling_orders: list[HaulingOrder] = field(default_factory=list)
