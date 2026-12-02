"""Domain-specific exceptions for CreatorOS."""


class CreatorOSError(Exception):
    """Base exception for CreatorOS operations."""


class DegradedEnvironmentError(CreatorOSError):
    """Raised when required dependencies (e.g., jsonschema, filelock) are missing."""


class PathSecurityError(CreatorOSError):
    """Raised on path traversal or workspace boundary violations."""


class ValidationError(CreatorOSError):
    """Raised when schema validation or referential integrity fails."""


class ConcurrencyError(CreatorOSError):
    """Raised when optimistic concurrency revision check fails."""


class DuplicateRecordError(CreatorOSError):
    """Raised when attempting to create a record with an existing ID."""


class RecordNotFoundError(CreatorOSError):
    """Raised when a requested record does not exist."""


class LifecycleError(CreatorOSError):
    """Raised on invalid content or task status transitions."""


class ApprovalRequiredError(CreatorOSError):
    """Raised when an action requires explicit human authorization."""


class BackupError(CreatorOSError):
    """Raised on backup creation, verification, or restore failures."""


class SessionCompletionError(CreatorOSError):
    """Raised when a completed session needs follow-up work after commit."""


class TransactionRecoveryRequired(CreatorOSError):
    """Raised when a prepared or unreadable transaction blocks the workspace."""
