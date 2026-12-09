"""Recognise files that exist to hold credentials, before an archive is extracted.

Nothing here reads a file's contents: the decision is made from the entry name only, and the
file is then skipped entirely so its bytes never reach the disk.
"""
from __future__ import annotations

import os

# exact file names (compared case-insensitively)
EXACT = {
    ".env", ".npmrc", ".netrc", ".pgpass", ".htpasswd", ".git-credentials", "credentials",
    "credentials.json", "service-account.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "keystore.jks", "secrets.yml", "secrets.yaml", "secrets.json",
}
# file extensions that are almost always key material
SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".jks", ".keystore", ".ppk", ".ovpn", ".kdbx")
# directory fragments that mark a credential store
FRAGMENTS = ("/.aws/credentials", "/.ssh/", "/.docker/config.json")


def is_secret_file(name: str) -> bool:
    """True when this archive entry exists to hold credentials."""
    p = name.replace("\\", "/").strip()
    if not p or p.endswith("/"):
        return False
    base = os.path.basename(p).lower()
    if base in EXACT:
        return True
    if base.startswith(".env."):  # .env.local, .env.production, ...
        return True
    if base.startswith(("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")):
        return True
    if base.endswith(SUFFIXES):
        return True
    low = "/" + p.lower().lstrip("/")
    return any(f in low for f in FRAGMENTS)


def secret_entries(names) -> list[str]:
    """The subset of archive entry names that must not be extracted, sorted for stable output."""
    return sorted({n.replace("\\", "/") for n in names if is_secret_file(n)})
