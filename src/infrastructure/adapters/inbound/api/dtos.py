from pydantic import BaseModel


class SyncResultDTO(BaseModel):
    entity: str
    count: int


class SyncResponseDTO(BaseModel):
    results: list[SyncResultDTO]


class SourceInfoDTO(BaseModel):
    name: str
    available: bool


class SourcesResponseDTO(BaseModel):
    sources: list[SourceInfoDTO]


class HealthResponseDTO(BaseModel):
    status: str
