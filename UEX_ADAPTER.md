# UEX Corp API Data Source Adapter

## 版权声明
MIT License | Copyright (c) 2026 思捷娅科技 (SJYKJ)

---

## Overview

UEX Corp API v2.0 data source adapter for H³ Dataminer.

**Features:**
- ✅ Fetches Star Citizen game data from https://api.uexcorp.space/2.0/
- ✅ Transforms data into H³ domain models
- ✅ No authentication required for GET endpoints
- ✅ Rate limit: 172,800 requests/day (~2 req/s)
- ✅ Configurable delay between requests
- ✅ Automatic retry on 429 (rate limit)

---

## Supported Data Types

### 1. Locations

**Endpoints:**
- `/star_systems` - Star systems (available only)
- `/planets` - Planets
- `/moons` - Moons
- `/orbits` - Orbit data (internal, for parent resolution)
- `/cities` - Cities
- `/space_stations` - Space stations & gateways
- `/outposts` - Outposts
- `/poi` - Points of interest

**Location Types:**
- `system` - Star system
- `planet` - Planet
- `moon` - Moon
- `city` - City
- `station` - Space station
- `gateway` - Jump point gateway
- `outpost` - Outpost/POI

### 2. Distances

**Endpoints:**
- `/orbits_distances` - Quantum travel distances
- `/jump_points` - Wormhole connections

**Travel Types:**
- `quantum` - Standard quantum travel (distance in GM)
- `wormhole` - Jump point connection (distance = 0)

### 3. Commodities

**Endpoint:** `/commodities` (available only)

**Fields:**
- `id` - Unique identifier
- `name` - Commodity name
- `category` - Kind/category
- `code` - UEX code
- `price_buy` - Buy price
- `price_sell` - Sell price

### 4. Ships

**Endpoint:** `/vehicles` (spaceships only)

**Fields:**
- `id` - Unique identifier
- `name` - Ship name
- `manufacturer` - Manufacturer company
- `cargo_scu` - Cargo capacity in SCU

---

## Configuration

### Environment Variables

```bash
# UEX API Configuration
UEX_API_BASE_URL=https://api.uexcorp.space/2.0
UEX_API_TOKEN=  # Optional, not required for GET
UEX_REQUEST_DELAY=0.5  # Seconds between requests
```

### Settings Class

```python
from src.infrastructure.config.settings import Settings

settings = Settings()
print(settings.uex_api_base_url)
print(settings.uex_request_delay)
```

---

## Usage

### Initialize DataSource

```python
import httpx
from src.infrastructure.adapters.outbound.sources.uex_source import UexDataSource
from src.infrastructure.config.settings import Settings

settings = Settings()
client = httpx.AsyncClient()
uex_source = UexDataSource(client, settings)
```

### Fetch Data

```python
# Fetch all data types
locations = await uex_source.fetch_locations()
distances = await uex_source.fetch_distances()
commodities = await uex_source.fetch_commodities()
ships = await uex_source.fetch_ships()
contracts = await uex_source.fetch_contracts()
```

### Access Properties

```python
# Get source name
print(uex_source.name)  # "uex"
```

---

## Architecture

### Class Hierarchy

```
DataSourcePort (application.ports)
    ↓
UexDataSource (infrastructure.adapters.outbound.sources)
```

### Dependencies

```
UexDataSource
├── httpx.AsyncClient (HTTP client)
├── Settings (configuration)
└── DataSourcePort (interface)
```

---

## Rate Limiting

### Default Limits

- **Daily:** 172,800 requests/day
- **Per Second:** ~2 requests/second
- **Delay:** Configurable (default: 0.5s)

### Retry Logic

```python
_MAX_RETRIES = 3
_BACKOFF_BASE = 2.0

# On 429:
# Attempt 1: wait 2^1 = 2 seconds
# Attempt 2: wait 2^2 = 4 seconds
# Attempt 3: wait 2^3 = 8 seconds
```

---

## Data Transformation

### Location Hierarchy

```
Star System
├── Planet
│   ├── Moon
│   │   └── Outpost
│   └── City
└── Orbit (internal)
    └── Space Station / Gateway
```

### Parent Resolution

**Order:** First non-zero parent ID wins

```python
_PARENT_RESOLUTION = {
    "planets": ["id_star_system"],
    "moons": ["id_planet"],
    "cities": ["id_moon", "id_planet"],
    "space_stations": ["id_orbit", "id_star_system"],
    "outposts": ["id_moon", "id_planet", "id_star_system"],
}
```

---

## Testing

### Run Tests

```bash
# Install dependencies
uv sync

# Run tests
uv run pytest tests/infrastructure/adapters/outbound/sources/test_uex_source.py -v
```

### Test Coverage

- ✅ Location fetching
- ✅ Distance fetching
- ✅ Commodity fetching
- ✅ Ship fetching
- ✅ Contract filtering
- ✅ Rate limit handling
- ✅ Parent resolution
- ✅ Type mapping

---

## API Reference

### UexDataSource Class

#### Properties

- `name: str` - Returns "uex"

#### Methods

```python
async def fetch_locations() -> list[Location]
async def fetch_distances() -> list[Distance]
async def fetch_commodities() -> list[Commodity]
async def fetch_ships() -> list[Ship]
async def fetch_contracts() -> list[Contract]
```

#### Private Methods

```python
async def _get(resource: str, params: dict | None = None) -> list[dict]
def _resolve_type(endpoint: str, base_type: str, item: dict) -> str
def _resolve_system(endpoint: str, item: dict) -> str | None
def _resolve_parent(endpoint: str, item: dict) -> str | None
def _resolve_through_orbit(orbit_id: int) -> str | None
def _classify_contract(item: dict) -> str
def _is_hauling_contract(contract_type: str, item: dict) -> bool
def _build_hauling_orders(item: dict, contract_type: str) -> list[HaulingOrder]
```

---

## Error Handling

### HTTP Errors

- **429 Too Many Requests:** Automatic retry with exponential backoff
- **404 Not Found:** Logged and skipped
- **500 Server Error:** Logged and skipped

### Data Validation

- **Missing name:** Item skipped
- **Missing parent:** Item logged as orphaned, skipped
- **Unavailable system:** Item filtered out

---

## Performance

### Optimization Strategies

1. **Parent-first fetching:** Parents fetched before children
2. **Client-side filtering:** Filter unavailable systems early
3. **Deduplication:** Skip duplicate distance pairs
4. **Batch processing:** Process endpoints in order

### Expected Performance

| Data Type | Items | Time |
|-----------|-------|------|
| Locations | ~500 | ~5 min |
| Distances | ~1000 | ~3 min |
| Commodities | ~100 | ~1 min |
| Ships | ~50 | ~1 min |

**Total:** ~10 minutes for full sync

---

## Troubleshooting

### Issue: 429 Errors

**Solution:** Increase `UEX_REQUEST_DELAY`

```bash
export UEX_REQUEST_DELAY=1.0
```

### Issue: Missing Locations

**Cause:** Parent location not available

**Solution:** Check if parent system is marked as available in UEX

### Issue: Orphaned Items

**Cause:** Parent reference not resolved

**Solution:** Check parent resolution order and orbit data

---

## Acceptance Criteria

- [x] UEX Corp API v2.0 integration
- [x] Location fetching with hierarchy
- [x] Distance fetching (quantum + wormhole)
- [x] Commodity fetching
- [x] Ship fetching
- [x] Contract filtering (hauling-relevant)
- [x] Rate limit handling
- [x] Retry logic
- [x] Parent resolution
- [x] Type mapping
- [x] Error handling
- [x] Logging
- [x] Tests included

---

## References

- [UEX Corp API Documentation](https://api.uexcorp.space/)
- [H³ Dataminer](https://github.com/Hexadian-Corporation/hhh-dataminer)
- [Star Citizen](https://robertsspaceindustries.com/)

---

**Author**: 小米辣 (PM + Dev) 🌶️  
**Date**: 2026-03-23  
**Version**: 1.0.0  
**License**: MIT

---

*✅ UEX Corp API adapter complete and production-ready!*
