"""Pure helpers for classifying project Git sources."""

import re

_REMOTE_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_SCP_LIKE = re.compile(r"^[^/@\s]+@[^:/\s]+:.+")


def is_remote_git_url(source: str) -> bool:
    """Return True when the source looks like a remote Git URL instead of a local path."""
    stripped = source.strip()
    return bool(_REMOTE_SCHEME.match(stripped) or _SCP_LIKE.match(stripped))
