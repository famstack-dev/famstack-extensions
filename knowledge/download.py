"""Downloading one big file so that a broken connection costs little.

The bytes go to `<file>.part`. An HTTP Range request resumes them after
each break. The file gets its name only when it is complete. Kiwix-serve
serves `*.zim` and never serves a half file.

An 18 GB Wikipedia breaks off at some point. Resuming is the normal path.
Standard library only: it runs on the host.
"""

from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.request
from pathlib import Path

CHUNK = 1 << 20


class DownloadError(Exception):
    """The file did not arrive: the one line the caller is shown."""


def fetch(url: str, target: Path, *, size: int = 0, tries: int = 5, wait: float = 5.0) -> None:
    """Download `url` to `target`, continuing `target`'s `.part` file.

    `size` is the expected length in bytes (0 when unknown). After a break
    the next try continues where the file ends. There are at most `tries`
    tries, and each waits `wait` seconds more than the one before. Raises
    DownloadError when the tries are used up. The `.part` file stays for the
    next run.
    """
    part = target.with_name(target.name + ".part")
    reason = ""
    for attempt in range(tries):
        if attempt:
            time.sleep(wait * attempt)
        try:
            if _append(url, part, size):
                part.replace(target)
                return
            reason = "the file is shorter than the catalog says"
        except (OSError, http.client.HTTPException) as error:
            reason = str(error)
    raise DownloadError(f"Download of {target.name} broke off ({reason}). "
                        f"Run `stack knowledge sync` again to continue it.")


def _append(url: str, part: Path, size: int) -> bool:
    """Request what `part` lacks and append it. True when the file is complete."""
    have = part.stat().st_size if part.exists() else 0
    if size and have > size:
        part.unlink()  # not a start of this file: begin again
        have = 0
    if size and have == size:
        return True
    request = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as error:
        if error.code == 416:  # the .part file already holds everything
            return True
        raise
    with response:
        if have and response.status != 206:
            have = 0  # the server ignored the Range: start the file again
        with part.open("ab" if have else "wb") as out:
            while chunk := response.read(CHUNK):
                out.write(chunk)
    return not size or part.stat().st_size == size
