"""Offline Shopify redirect CSV checks. Run with Python 3.9+."""
import argparse
import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit


HEADERS = ("Redirect from", "Redirect to")
RESERVED_NAMES = {
    "a", "apps", "application", "cart", "carts", "community", "orders",
    "services", "shop", "tools",
}
RESERVED_FIXED = {
    "/products", "/collections", "/collections/all",
    "/collections/vendors", "/collections/types",
}


@dataclass
class Diagnostic:
    severity: str
    code: str
    line: int
    message: str


def path_key(value):
    path = urlsplit(value).path
    return path.rstrip("/") or "/"


def local_url(value):
    return value.startswith("/") and not value.startswith("//")


def valid_url(value, external=False):
    if not value or any(ch.isspace() or ord(ch) < 32 for ch in value):
        return False
    if "\\" in value:
        return False
    try:
        parts = urlsplit(value)
        if local_url(value):
            return not parts.netloc
        return (external and parts.scheme in {"http", "https"}
                and bool(parts.hostname) and parts.username is None
                and parts.password is None)
    except ValueError:
        return False


def reserved(path):
    return path in RESERVED_FIXED or path.split("/")[1] in RESERVED_NAMES


def audit(path, active_file=None):
    diagnostics, edges, origins, blocked = [], {}, {}, set()
    count = 0

    def issue(severity, code, line, message):
        diagnostics.append(Diagnostic(severity, code, line, message))

    def result():
        return {"rows": count, "errors": sum(d.severity == "error" for d in diagnostics),
                "warnings": sum(d.severity == "warning" for d in diagnostics),
                "diagnostics": [asdict(d) for d in diagnostics]}

    active = None
    if active_file is not None:
        active = set()
        for line, value in enumerate(active_file.read_text(encoding="utf-8-sig").splitlines(), 1):
            value = value.strip()
            if not value or value.startswith("#"):
                continue
            if not valid_url(value) or "?" in value or "#" in value:
                raise ValueError(f"active paths file line {line}: expected a bare root-relative path")
            active.add(path_key(value))

    with path.open(encoding="utf-8-sig", newline="") as content:
        reader = csv.reader(content, strict=True)
        header = next(reader, None)
        if header is None or len(header) != 2 or set(header) != set(HEADERS):
            issue("error", "headers", 1, "Expected exactly Redirect from,Redirect to.")
            return result()
        src_index, tgt_index = [header.index(key) for key in HEADERS]
        while True:
            line = reader.line_num + 1
            try:
                row = next(reader)
            except StopIteration:
                break
            if not row:
                continue
            count += 1
            if len(row) != 2:
                issue("error", "columns", line, "Expected exactly two columns.")
                continue
            source, target = row[src_index].strip(), row[tgt_index].strip()
            if not valid_url(source) or "?" in source or "#" in source:
                issue("error", "source", line, "Source must be a root-relative path without a query or fragment.")
                continue
            if not valid_url(target, external=True):
                issue("error", "target", line, "Target must be a root-relative path or an HTTP(S) URL without credentials.")
                continue
            key = path_key(source)
            if reserved(key):
                issue("error", "reserved-source", line, f"Shopify reserves {key}.")
            if active is not None and key in active:
                issue("error", "active-source", line, f"{key} appears in the active-path inventory.")
            if local_url(target):
                if "?" in target:
                    issue("warning", "target-query", line, "Verify the target query string in a draft/test store.")
            if key in edges:
                old_target, old_line = edges[key]
                if old_target == target:
                    issue("warning", "duplicate", line, f"Same redirect as line {old_line}.")
                else:
                    issue("error", "conflict", line, f"Source has a different target on line {old_line}.")
                    blocked.add(key)
                continue
            edges[key] = target, line
            origins[key] = line

    for key, (target, line) in edges.items():
        if key in blocked or not local_url(target):
            continue
        destination = path_key(target)
        if active is not None and destination not in active and destination not in edges:
            issue("warning", "target-unverified", line, f"{destination} is absent from the active-path inventory.")
        if destination in edges and destination != key and destination not in blocked:
            issue("warning", "chain", line, f"{key} points to another redirect ({destination}, line {origins[destination]}).")

    # O(n) cycle detection, including self-loops, without Python recursion.
    done = set()
    for origin in edges:
        trail, indexes = [], {}
        key = origin
        while key in edges and key not in done and key not in blocked:
            if key in indexes:
                cycle = trail[indexes[key]:] + [key]
                issue("error", "loop", origins[key], " → ".join(cycle))
                break
            indexes[key] = len(trail)
            trail.append(key)
            target = edges[key][0]
            if not local_url(target):
                break
            key = path_key(target)
        done.update(trail)

    diagnostics.sort(key=lambda d: (d.line, d.severity, d.code))
    return result()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path, metavar="CSV")
    parser.add_argument("--active-paths", type=Path, metavar="FILE")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable report.")
    args = parser.parse_args(argv)
    try:
        report = audit(args.csv_file, args.active_paths)
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        if args.json:
            print(json.dumps({"input_error": str(exc)}))
        else:
            print(f"Input error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for d in report["diagnostics"]:
            print("line {line}: {severity} [{code}] {message}".format(**d))
        print(f"{report['rows']} row(s): {report['errors']} error(s), {report['warnings']} warning(s).")
    return int(bool(report["errors"]))


if __name__ == "__main__":
    sys.exit(main())
