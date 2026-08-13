"""Business rules for messaging. Since ADR-0009, this is limited to how a
GOS user is addressed in Matrix — Matrix itself owns everything else a
"conversation" or "message" domain model used to."""

from gos.modules.messaging.domain.errors import MatrixProvisioningError
from gos.modules.messaging.domain.matrix_identity import matrix_localpart_for, matrix_user_id_for

__all__ = [
    "MatrixProvisioningError",
    "matrix_localpart_for",
    "matrix_user_id_for",
]
