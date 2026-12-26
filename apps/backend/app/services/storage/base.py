from __future__ import annotations

from dataclasses import dataclass
from typing import BinaryIO, Protocol

from .images import ImageMetadata


@dataclass(frozen=True, slots=True)
class StagedThumbnail:
    token: str
    file_size: int
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class StagedFile:
    token: str
    file_size: int
    file_hash: str
    mime_type: str
    image: ImageMetadata | None = None
    extension: str | None = None
    thumbnail: StagedThumbnail | None = None
    detail: StagedThumbnail | None = None


@dataclass(frozen=True, slots=True)
class StagedDeletion:
    token: str
    file_key: str


class StorageProvider(Protocol):
    driver: str

    async def stage(
        self,
        source: BinaryIO,
        *,
        extension: str,
        max_bytes: int,
        inspect_image: bool = False,
        image_profile: str | None = None,
    ) -> StagedFile: ...

    async def inspect_image(
        self, file_key: str, *, expected_hash: str, mime_type: str, max_bytes: int
    ) -> ImageMetadata: ...

    async def commit(
        self,
        staged: StagedFile,
        *,
        file_key: str,
        thumb_file_key: str | None = None,
        detail_file_key: str | None = None,
    ) -> None: ...

    async def discard(self, staged: StagedFile) -> None: ...

    async def exists(self, file_key: str) -> bool: ...

    async def stage_delete(self, file_key: str) -> StagedDeletion: ...

    async def restore(self, deletion: StagedDeletion) -> None: ...

    async def purge(self, deletion: StagedDeletion) -> None: ...

    async def pending_deletions(self) -> list[StagedDeletion]: ...


__all__ = ["StagedDeletion", "StagedFile", "StorageProvider"]
