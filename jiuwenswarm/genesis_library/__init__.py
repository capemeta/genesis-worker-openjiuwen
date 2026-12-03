"""Genesis Library: standalone personal file & task artifact management package."""

from jiuwenswarm.genesis_library.router import (
    GENESIS_LIBRARY_PREFIX,
    dispatch_genesis_library_request,
)

__all__ = [
    "GENESIS_LIBRARY_PREFIX",
    "dispatch_genesis_library_request",
]
