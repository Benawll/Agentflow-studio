"""Domain-specific exceptions."""


class DomainError(Exception):
    """Base class for all domain errors."""


class InvalidDocumentError(DomainError):
    """Raised when a document or chunk violates domain invariants."""


class InvalidQueryError(DomainError):
    """Raised when a user query violates domain invariants."""


class InvalidAgentRunTransitionError(DomainError):
    """Raised when an AgentRun state transition is invalid."""


class CitationRequiredError(DomainError):
    """Raised when a RAG response lacks mandatory source citations."""
