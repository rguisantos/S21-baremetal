#!/usr/bin/env python3
"""Verify the p3s EAGL/Panfrost shim patch (0168) as text.

The patch is applied by the s21xnu xnu workflow to the XNU build tree; this
verifier reads the patch as text (the build tree is not in this repository)
and checks the four files, the final four-launch limit and the injection
points.  It is the p3s counterpart of verify_wifi_0149.py.

Usage: verify_eagl_0168.py [--json report.json]
Exit 0 when every check passes.
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCH = HERE / "0168-s21-p3s-eagl-backboardd-env.patch"

FILES = [
    "bsd/conf/files",
    "bsd/dev/s21_eagl.c",
    "bsd/kern/kern_exec.c",
    "bsd/kern/sweet_amfi.c",
]


def read_patch() -> str:
    if not PATCH.is_file():
        raise SystemExit(f"missing {PATCH}")
    return PATCH.read_text()


def new_file_block(text: str, path: str) -> str:
    """The '+' lines of a new-file diff, without the leading '+'."""
    marker = f"+++ b/{path}\n"
    at = text.find(marker)
    if at < 0:
        return ""
    end = text.find("\ndiff --git ", at)
    block = text[at + len(marker):end if end >= 0 else len(text)]
    lines = []
    for line in block.splitlines():
        if line.startswith("+"):
            lines.append(line[1:])
        elif line.startswith((" ", "\t")):
            lines.append(line[1:] if line.startswith(" ") else line)
    return "\n".join(lines)


def hunk(text: str, path: str) -> str:
    at = text.find(f"+++ b/{path}\n")
    if at < 0:
        return ""
    end = text.find("\ndiff --git ", at)
    return text[at:end if end >= 0 else len(text)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="write the report as JSON")
    args = ap.parse_args()

    text = read_patch()
    checks = []

    def check(name: str, ok: bool, detail=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    for path in FILES:
        check(f"patch touches {path}", f"+++ b/{path}\n" in text)

    eagl = new_file_block(text, "bsd/dev/s21_eagl.c")
    check("s21_eagl.c is a new file", bool(eagl))
    check("s21_eagl.c has the backboardd target",
          '#define S21EAGL_TARGET         "/usr/libexec/backboardd"' in eagl)
    check("s21_eagl.c has the Mesa shim path",
          '#define S21EAGL_SHIM           "/usr/bin/libs21eagl.dylib"' in eagl)
    check("s21_eagl.c final limit is four",
          "#define S21EAGL_MAX_LAUNCHES   4" in eagl)
    check("s21_eagl.c has no old two-launch limit",
          "#define S21EAGL_MAX_LAUNCHES   2" not in eagl)
    check("s21_eagl.c comment says first four",
          "The first four" in eagl and "first two" not in eagl)
    check("s21_eagl.c parses the s21eagl boot-arg",
          'PE_parse_boot_argn("s21eagl"' in eagl)
    check("s21_eagl.c checks the shim with vnode_lookup",
          "vnode_lookup(S21EAGL_SHIM" in eagl)
    check("s21_eagl.c injects DYLD_INSERT_LIBRARIES",
          "DYLD_INSERT_LIBRARIES=" in eagl)
    check("s21_eagl.c uses the SWEET board guard",
          "ARM64_BOARD_CONFIG_SWEET" in eagl)

    kern = hunk(text, "bsd/kern/kern_exec.c")
    check("kern_exec.c calls s21_eagl_env", "s21_eagl_env(" in kern)
    check("kern_exec.c adds the user string",
          "exec_add_user_string(" in kern and "ip_envc++" in kern)
    check("kern_exec.c is guarded by SWEET",
          "ARM64_BOARD_CONFIG_SWEET" in kern)

    amfi = hunk(text, "bsd/kern/sweet_amfi.c")
    check("sweet_amfi.c declares s21_eagl_dyld_flags",
          "s21_eagl_dyld_flags(void)" in amfi)
    check("sweet_amfi.c uses the dyld policy op",
          "SWEET_AMFI_OP_CHECK_DYLD_POLICY" in amfi)
    check("sweet_amfi.c marks the injected process",
          "injected" in amfi and "S21EAGL-kernel" in amfi)

    check("patch has no leftover two-launch text",
          "first two" not in text and "MAX_LAUNCHES   2" not in text)

    report = {
        "schema": "s21xnu-p3s-eagl-0168/1",
        "patch": PATCH.name,
        "checks": checks,
        "passed": sum(1 for c in checks if c["ok"]),
        "total": len(checks),
    }
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2) + "\n")
    for c in checks:
        print(("PASS " if c["ok"] else "FAIL ") + c["name"])
    print(f"{report['passed']}/{report['total']} checks")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())