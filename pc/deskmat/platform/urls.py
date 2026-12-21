"""Links on Windows: the browser or app command with the address put in (pure, so it can be tested anywhere)."""
from __future__ import annotations

import re


def browser_argv(command: str, url: str) -> list[str]:
    """Turns a registry command like '"C:\\...\\chrome.exe" --single-argument %1' into a list with the link in it."""
    parts: list[str] = []
    for tok in re.findall(r'"[^"]*"|\S+', command):
        parts.append(tok[1:-1] if tok.startswith('"') and tok.endswith('"') else tok)
    out, placed = [], False
    for tok in parts:
        if "%1" in tok or "%L" in tok.upper():
            out.append(tok.replace("%1", url).replace("%L", url).replace("%l", url))
            placed = True
        elif re.fullmatch(r"%\*|%[2-9]", tok):
            continue
        else:
            out.append(tok)
    if not placed:
        out.append(url)
    return out
