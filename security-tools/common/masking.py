def mask_secret(value: str) -> str:
    """Never return a full secret: keep at most the first 2 chars."""
    if not value:
        return ""
    return value[:2] + "*" * 6 if len(value) > 6 else "*" * 6
