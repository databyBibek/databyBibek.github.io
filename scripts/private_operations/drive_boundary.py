"""Transport-neutral, read-only Drive intake preparation."""

from dataclasses import dataclass, field
import re
from typing import Protocol

from private_library.contracts import DiscoverySnapshot, Observation, SourceIdentity


MEDIA_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
_ID = re.compile(r"[A-Za-z0-9_-]{1,160}\Z")


@dataclass(frozen=True)
class DriveEntry:
    file_id: str = field(repr=False)
    parent_id: str = field(repr=False)
    version: str = field(repr=False)
    mime_type: str
    trashed: bool = False


class ReadOnlyDrive(Protocol):
    def manifest(self, folder_id: str, limit: int) -> tuple[DriveEntry, ...]: ...
    def metadata(self, file_id: str) -> DriveEntry: ...
    def download(self, file_id: str, version: str, max_bytes: int) -> bytes: ...


class DriveBoundary:
    def __init__(self, transport: ReadOnlyDrive, folder_id: str, mime_types: frozenset[str],
                 *, max_items: int = 500, max_bytes: int = 8_000_000):
        if not _ID.fullmatch(folder_id) or not mime_types:
            raise ValueError("invalid_drive_boundary")
        if not 1 <= max_items <= 5000 or not 1 <= max_bytes <= 32_000_000:
            raise ValueError("invalid_drive_limits")
        self._transport = transport
        self._folder = folder_id
        self._mime_types = frozenset(mime_types)
        self._max_items = max_items
        self._max_bytes = max_bytes

    def _eligible(self, entry):
        return (
            isinstance(entry, DriveEntry) and not entry.trashed
            and entry.parent_id == self._folder
            and _ID.fullmatch(entry.file_id) and re.fullmatch(r"[0-9]{1,40}", entry.version)
            and entry.mime_type in self._mime_types
        )

    def discover(self, observed_at: int) -> DiscoverySnapshot:
        entries = self._transport.manifest(self._folder, self._max_items + 1)
        if len(entries) > self._max_items:
            raise ValueError("drive_inventory_limit")
        items = {}
        for entry in entries:
            if self._eligible(entry):
                if entry.file_id in items:
                    raise ValueError("drive_manifest_inconsistent")
                identity = SourceIdentity("drive", entry.file_id)
                items[entry.file_id] = Observation(identity, entry.version, entry.mime_type)
        # A bounded read never implies deletion or revocation from absence alone.
        return DiscoverySnapshot("private-drive", observed_at, False, tuple(items.values()))

    def read(self, registry, lease) -> bytes:
        identity, revision = lease.identity, lease.revision
        if identity.provider != "drive" or not _ID.fullmatch(identity.file_id):
            raise PermissionError("drive_revision_unavailable")

        def verify(entry):
            if not self._eligible(entry) or entry.file_id != identity.file_id or entry.version != revision:
                raise PermissionError("drive_revision_unavailable")

        def verify_lease():
            registry.assert_active_lease(lease)

        verify_lease()
        before = self._transport.metadata(identity.file_id)
        verify(before)
        payload = self._transport.download(identity.file_id, revision, self._max_bytes)
        if type(payload) is not bytes or not 0 < len(payload) <= self._max_bytes:
            raise ValueError("drive_payload_invalid")
        after = self._transport.metadata(identity.file_id)
        verify(after)
        if after != before:
            raise PermissionError("drive_revision_unavailable")
        verify_lease()
        return payload


class GoogleDriveFiles:
    """Build narrowly scoped Google Drive GETs for an injected bounded transport.

    The deployment owns HTTPS, token acquisition and streaming response limits.
    Workspace-native exports use their dedicated extractors instead of this blob adapter.
    """

    def __init__(self, get):
        self._get = get

    @staticmethod
    def _entry(data):
        parents = data.get("parents", [])
        parent = parents[0] if type(parents) is list and len(parents) == 1 else ""
        return DriveEntry(data["id"], parent, data["version"], data["mimeType"], data["trashed"])

    def manifest(self, folder_id, limit):
        if not _ID.fullmatch(folder_id) or not 1 <= limit <= 5001:
            raise ValueError("invalid_drive_manifest")
        entries = []
        tokens = set()
        params = {"q": f"'{folder_id}' in parents and trashed = false",
                  "fields": "nextPageToken,incompleteSearch,files(id,parents,version,mimeType,trashed)",
                  "spaces": "drive"}
        while len(entries) < limit:
            result = self._get("/drive/v3/files", {**params, "pageSize": min(100, limit - len(entries))},
                               max_bytes=1_000_000)
            if result.get("incompleteSearch", False):
                raise ValueError("drive_manifest_incomplete")
            entries.extend(self._entry(item) for item in result["files"])
            token = result.get("nextPageToken")
            if not token:
                return tuple(entries)
            if type(token) is not str or token in tokens or len(token) > 2048 or len(tokens) >= 100:
                raise ValueError("invalid_drive_pagination")
            tokens.add(token)
            params["pageToken"] = token
        return tuple(entries)

    def metadata(self, file_id):
        if not _ID.fullmatch(file_id):
            raise ValueError("invalid_drive_id")
        return self._entry(self._get(f"/drive/v3/files/{file_id}",
                                     {"fields": "id,parents,version,mimeType,trashed"}, max_bytes=4096))

    def download(self, file_id, version, max_bytes):
        if not _ID.fullmatch(file_id) or not re.fullmatch(r"[0-9]{1,40}", version):
            raise ValueError("invalid_drive_id")
        return self._get(f"/drive/v3/files/{file_id}", {"alt": "media"}, max_bytes=max_bytes)
