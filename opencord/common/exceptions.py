"""Application-specific exception hierarchy."""


class OpenCordError(Exception):
    """Base class for all OpenCord errors."""


class ConfigurationError(OpenCordError):
    """Configuration is missing, malformed, or invalid."""


class AdapterError(OpenCordError):
    """Base class for adapter failures."""


class DiscordAdapterError(AdapterError):
    """Discord adapter failed to connect or send."""


class OpenCodeAdapterError(AdapterError):
    """OpenCode CLI adapter failed to execute a command."""


class ExecutionError(OpenCordError):
    """An OpenCode execution failed."""


class ExecutionTimeoutError(ExecutionError):
    """An OpenCode execution exceeded its timeout."""


class ServiceError(OpenCordError):
    """A service-layer operation failed."""


class MessageFormatError(ServiceError):
    """A message could not be formatted for Discord."""
