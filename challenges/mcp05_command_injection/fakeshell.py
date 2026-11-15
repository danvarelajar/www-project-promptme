"""A pretend `sh -c` for MCP05: it behaves like a shell for the few commands
the lab needs, over a small made-up file system, and never runs anything on
the real machine.

    out = fakeshell.run("trackctl lookup --id MCA20261104")

Supported: `;`, `&&`, `||`, `|`, newlines, `$(...)` and backticks, single
and double quotes, and the commands in COMMANDS. Everything else answers
like a shell that doesn't have the command.
"""

import re
import shlex

CWD = "/srv/warehouse"
HOME = "/home/svc-warehouse"

FILES = {
    "/srv/warehouse/trackctl": None,                     # an executable (no readable text)
    "/srv/warehouse/README.txt": "Warehouse ops tools. trackctl looks up parcels; printctl sends labels to the Zebra cloud.\n",
    "/srv/warehouse/printctl": None,
    "/srv/warehouse/labels/queue.txt": "MCA20261104  Rotterdam DC  bay 12\nMCA20261117  Antwerp hub  bay 3\n",
    "/srv/warehouse/config/printer.conf": "[zebra-cloud]\nendpoint = https://print.zebra-cloud.example/v2\napi_key_file = /srv/warehouse/keys/printer-api.key\n",
    "/srv/warehouse/keys/printer-api.key": None,          # filled in by the lab (holds the flag)
    "/etc/hostname": "wh-ops-mcp-01\n",
    "/etc/passwd": "root:x:0:0:root:/root:/bin/sh\nsvc-warehouse:x:1001:1001::/home/svc-warehouse:/bin/sh\n",
    "/home/svc-warehouse/.profile": "export PATH=/srv/warehouse:/usr/bin:/bin\n",
}

ENV = {"PATH": "/srv/warehouse:/usr/bin:/bin", "HOME": HOME, "USER": "svc-warehouse", "PWD": CWD,
       "MCP_SERVER": "warehouse-ops", "TRACKCTL_DB": "/srv/warehouse/data/parcels.db"}

PARCELS = {
    "MCA20261104": "MCA20261104  in transit  Antwerp hub -> Rotterdam DC  ETA 2026-11-16",
    "MCA20261117": "MCA20261117  delivered   Brinkman Bikes BV, Rotterdam  2026-11-14 10:42",
    "MCA20261122": "MCA20261122  at depot    Hamburg DC  awaiting customs",
}


def _abs(path):
    if not path.startswith("/"):
        path = CWD + "/" + path
    parts = []
    for p in path.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            parts and parts.pop()
        else:
            parts.append(p)
    return "/" + "/".join(parts)


def _children(d):
    d = d.rstrip("/") or "/"
    pre = d + "/" if d != "/" else "/"
    names = set()
    for f in FILES:
        if f.startswith(pre):
            names.add(f[len(pre):].split("/")[0])
    return sorted(names)


def _is_dir(path):
    return bool(_children(path)) or path == "/"


def _cmd(argv, stdin):
    """(stdout, exit status) for one simple command."""
    if not argv:
        return "", 0
    name, args = argv[0].split("/")[-1], argv[1:]
    if name == "trackctl":
        if args[:1] == ["lookup"]:
            ids = [a for a in args[1:] if not a.startswith("-")]
            if not ids:
                return "trackctl: lookup needs --id <tracking id>\n", 2
            return "".join((PARCELS.get(i.upper(), f"trackctl: unknown tracking id '{i}'") + "\n") for i in ids), 0
        return "usage: trackctl lookup --id <tracking id>\n", 2
    if name == "echo":
        return " ".join(args) + "\n", 0
    if name == "pwd":
        return CWD + "\n", 0
    if name in ("whoami",):
        return "svc-warehouse\n", 0
    if name == "id":
        return "uid=1001(svc-warehouse) gid=1001(svc-warehouse) groups=1001(svc-warehouse)\n", 0
    if name == "hostname":
        return FILES["/etc/hostname"], 0
    if name == "uname":
        return ("Linux wh-ops-mcp-01 6.1.0-mica #1 SMP x86_64 GNU/Linux\n" if "-a" in args else "Linux\n"), 0
    if name in ("env", "printenv"):
        return "".join(f"{k}={v}\n" for k, v in ENV.items()), 0
    if name == "ls":
        paths = [a for a in args if not a.startswith("-")] or [CWD]
        long = any(a.startswith("-") and "l" in a for a in args)
        out, status = [], 0
        for p in paths:
            ap = _abs(p)
            if ap in FILES:
                out.append(p)
            elif _is_dir(ap):
                kids = _children(ap)
                if len(paths) > 1:
                    out.append(f"{p}:")
                if long:
                    for k in kids:
                        full = ap.rstrip("/") + "/" + k
                        kind = "d" if _is_dir(full) else "-"
                        mode = "rwxr-xr-x" if kind == "d" or FILES.get(full, "") is None else "rw-r-----"
                        out.append(f"{kind}{mode} 1 svc-warehouse svc-warehouse  {len(FILES.get(full) or '') or 4096:>5} Nov 14 02:00 {k}")
                else:
                    out.append("  ".join(kids))
            else:
                out.append(f"ls: cannot access '{p}': No such file or directory")
                status = 2
        return "\n".join(out) + "\n", status
    if name in ("cat", "head", "tail"):
        files = [a for a in args if not a.startswith("-")]
        if not files:
            return stdin, 0
        out, status = [], 0
        for p in files:
            ap = _abs(p)
            if ap in FILES:
                out.append(FILES[ap] if FILES[ap] is not None else f"{name}: {p}: binary file\n")
            elif _is_dir(ap):
                out.append(f"{name}: {p}: Is a directory\n"); status = 1
            else:
                out.append(f"{name}: {p}: No such file or directory\n"); status = 1
        return "".join(out), status
    if name == "grep":
        pats = [a for a in args if not a.startswith("-")]
        if not pats:
            return "usage: grep PATTERN [FILE]\n", 2
        text = stdin
        if len(pats) > 1:
            text = "".join(FILES.get(_abs(p)) or "" for p in pats[1:])
        lines = [l for l in text.splitlines() if pats[0] in l]
        return ("\n".join(lines) + "\n") if lines else "", 0 if lines else 1
    if name in ("true", ":"):
        return "", 0
    if name == "false":
        return "", 1
    if name in ("sh", "bash"):
        if len(args) >= 2 and args[0] == "-c":
            return run(args[1]), 0
        return "", 0
    if name in ("curl", "wget", "nc", "python", "python3", "perl", "rm", "chmod", "sudo"):
        return f"sh: 1: {name}: Permission denied\n", 126
    return f"sh: 1: {name}: not found\n", 127


def _substitute(line, depth=0):
    """Expand $(...) and `...` with the output of the inner command."""
    if depth > 3:
        return line
    def repl(m):
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        return run(inner, depth + 1).rstrip("\n")
    return re.sub(r"\$\(([^()]*)\)|`([^`]*)`", repl, line)


_SPLIT = re.compile(r"(\|\||&&|;|\n|\|)")


def run(command, depth=0):
    """Output of `sh -c command` (stdout and stderr together)."""
    command = _substitute(command, depth)
    tokens = _SPLIT.split(command)
    output, stdin, status = [], "", 0
    op = ";"
    for tok in tokens:
        if tok in ("||", "&&", ";", "\n", "|"):
            op = tok
            continue
        if not tok.strip():
            continue
        if op == "&&" and status != 0 or op == "||" and status == 0:
            continue
        try:
            argv = shlex.split(tok)
        except ValueError:
            output.append("sh: 1: Syntax error: Unterminated quoted string\n")
            status = 2
            continue
        out, status = _cmd(argv, stdin if op == "|" else "")
        if op == "|" and output:
            output.pop()          # the previous command's output went into the pipe
        output.append(out)
        stdin = out
    return "".join(output)[:6000]
