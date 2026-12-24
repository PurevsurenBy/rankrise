import hashlib
from dataclasses import dataclass, field
from datetime import datetime

from rankrise.identity.domain.model import PlatformAccount


@dataclass(frozen=True, slots=True)
class Tombstone:
    """Proof that an account was deleted, without saying whose it was (docs/data-retention.md)."""

    identity_hash: str
    deleted_at: datetime


@dataclass(frozen=True, slots=True)
class IdentityHasher:
    """Salted hash of a platform account. A different salt no longer matches old tombstones."""

    salt: str = field(repr=False)

    def __call__(self, account: PlatformAccount) -> str:
        text = f"{self.salt}{account.provider.value}:{account.external_id}"
        return hashlib.sha256(text.encode()).hexdigest()
