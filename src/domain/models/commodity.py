from dataclasses import dataclass


@dataclass
class Commodity:
    id: str
    name: str
    category: str
    price_buy: float = 0.0
    price_sell: float = 0.0
