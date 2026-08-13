"""Capability contracts.

Standard 9 and Golden Rules 3 and 11: the kernel depends on `Cache`, not
`RedisCache`; on `ObjectStorage`, not `S3`. Every interface here is a
`Protocol`, so an implementation satisfies it by shape and never has to import
the kernel to be usable by it — the dependency arrow points inward, as
Standard 3 requires.
"""

from gos.kernel.contracts.cache import Cache
from gos.kernel.contracts.repository import Repository, UnitOfWork
from gos.kernel.contracts.secrets import SecretStore
from gos.kernel.contracts.storage import ObjectStorage, StoredObject

__all__ = [
    "Cache",
    "ObjectStorage",
    "Repository",
    "SecretStore",
    "StoredObject",
    "UnitOfWork",
]
