from __future__ import annotations


class AiAgentError(Exception):
    """Base exception for package-level failures."""


class AiAgentConfigError(AiAgentError):
    """Raised when required runtime configuration is missing or invalid."""


class AiAgentDatabaseError(AiAgentError):
    """Raised when database access fails."""


class AiAgentExternalServiceError(AiAgentError):
    """Raised when an external provider cannot complete a request."""


class AiAgentValidationError(AiAgentError):
    """Raised when caller input violates a workflow contract."""
