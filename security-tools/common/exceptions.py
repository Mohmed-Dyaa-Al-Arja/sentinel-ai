class ToolError(Exception):
    """Safe-to-store error (never contains secrets)."""


class ToolNotInstalled(ToolError):
    pass


class ToolTimeout(ToolError):
    pass


class UnauthorizedTarget(ToolError):
    pass
