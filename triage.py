"""Review the evidence in a paginated, local JSON mailbox."""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from contextlib import suppress
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


FOLDERS = ("inbox", "drafts", "sent", "archive")
KINDS = ("draft", "accepted", "sent")
EVIDENCE_FOLDERS = {"draft": ("drafts",), "accepted": ("inbox", "archive"), "sent": ("sent",)}
COLUMNS = ("folder", "pages", "records", "in_window", "originals", "forwards", "coverage")


def unique_fields(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f"duplicate JSON key: {key!r}")
        record[key] = value
    return record


def invalid_constant(token):
    raise ValueError(f"invalid JSON number: {token}")


def load_json(path):
    try:
        with open(path, encoding="utf-8") as source:
            return json.load(source, object_pairs_hook=unique_fields, parse_constant=invalid_constant)
    except RecursionError as error:
        raise ValueError("JSON nesting is too deep") from error


def field(record, key, expected=str):
    if not isinstance(record, dict):
        raise ValueError(f"expected an object containing {key}")
    value = record.get(key)
    if not isinstance(value, expected):
        raise ValueError(f"invalid or missing {key}")
    if expected is str and (not value.strip() or not value.isprintable()):
        raise ValueError(f"invalid or missing {key}")
    return value


def instant(value):
    if not value.isprintable() or re.search(r"[.,][0-9]{7}", value):
        raise ValueError(f"invalid timestamp or fractional precision: {value!r}")
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        # Older fromisoformat versions accept only three or six fractional digits.
        stamp = datetime.strptime(value.replace(" ", "T", 1), "%Y-%m-%dT%H:%M:%S.%f%z")
    else:
        if stamp.utcoffset() is None:
            raise ValueError(f"timestamp needs an explicit UTC offset: {value!r}")
        # fromisoformat normalizes offsets such as +02:99. %z checks each component.
        offset = value[max(value.rfind("+"), value.rfind("-")):]
        if len(offset) == 3:
            offset += "00"
        zone = datetime.strptime(offset.replace(",", "."), "%z").tzinfo
        stamp = stamp.replace(tzinfo=zone)
    return stamp.astimezone(timezone.utc)


def walk_pages(folder, name):
    pages = field(folder, "pages", dict)
    cursor = field(folder, "first")
    visited = set()
    while cursor is not None:
        if cursor in visited:
            raise ValueError(f"{name}: cursor cycle at {cursor}")
        if cursor not in pages:
            raise ValueError(f"{name}: missing page {cursor}")
        visited.add(cursor)
        page = pages[cursor]
        yield field(page, "items", list)
        if "next" not in page:
            raise ValueError(f"{name}: page {cursor} has no next field")
        cursor = None if page["next"] is None else field(page, "next")
    if len(visited) != len(pages):
        raise ValueError(f"{name}: unreachable pages")


def review(mailbox, start, end):
    folders = field(mailbox, "folders", dict)
    unexpected = folders.keys() - set(FOLDERS)
    if unexpected:
        raise ValueError(f"unknown folder: {min(unexpected)!r}")
    coverage = []
    originals = {}
    copies = {}
    for folder in FOLDERS:
        row = dict.fromkeys(COLUMNS, 0)
        row.update(folder=folder, coverage="missing")
        coverage.append(row)
        if folder not in folders:
            continue
        for items in walk_pages(folders[folder], folder):
            row["pages"] += 1
            row["records"] += len(items)
            for record in items:
                record_id = field(record, "id")
                if record_id in originals or record_id in copies:
                    raise ValueError(f"duplicate record id: {record_id}")
                at = instant(field(record, "at"))
                inside = start <= at < end
                if "forward_of" in record:
                    target = field(record, "forward_of")
                    if "kind" in record or "case" in record:
                        raise ValueError(f"forward {record_id} also declares original evidence")
                    copies[record_id] = (target, inside)
                    bucket = "forwards"
                else:
                    kind = field(record, "kind")
                    case = field(record, "case")
                    if folder not in EVIDENCE_FOLDERS.get(kind, ()):
                        raise ValueError(f"{record_id}: invalid {kind} evidence in {folder}")
                    originals[record_id] = (at, record_id, case, kind)
                    bucket = "originals"
                if inside:
                    row["in_window"] += 1
                    row[bucket] += 1
        row["coverage"] = "complete"

    events = sorted(event for event in originals.values() if start <= event[0] < end)
    forwards = []
    for copy_id, (target, inside) in sorted(copies.items()):
        if target in copies:
            raise ValueError(f"{copy_id}: forward_of must refer directly to an original")
        if inside:
            if target not in originals:
                status = "original unavailable"
            elif start <= originals[target][0] < end:
                status = "original in window"
            else:
                status = "original outside window"
            forwards.append((copy_id, target, status))
    return coverage, events, forwards


def write_report(zone, start, end, coverage, events, forwards, cases):
    def local(value):
        return value.astimezone(zone).isoformat()

    print(f"window [{local(start)}, {local(end)}) {zone}")
    for at, record_id, case, kind in events:
        print(f"event {local(at)}  {record_id}  {case}  {kind}")
    for copy_id, target, status in forwards:
        print(f"forward {copy_id} -> {target} ({status})")
    for case in sorted(cases):
        observed = ", ".join(kind for kind in KINDS if kind in cases[case])
        print(f"case {case}: {observed}")
    for row in coverage:
        if row["coverage"] == "missing":
            print(f"missing folder: {row['folder']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mailbox", help="local mailbox JSON file")
    parser.add_argument("--start", help="inclusive timestamp with UTC offset")
    parser.add_argument("--end", help="exclusive timestamp with UTC offset")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--coverage", action="store_true", help="write folder counts as CSV")
    mode.add_argument("--check", metavar="FILE", help="check a case and claim from a JSON file")
    args = parser.parse_args()
    try:
        mailbox = load_json(args.mailbox)
        zone = ZoneInfo(field(mailbox, "zone"))
        start = instant(args.start if args.start is not None else field(mailbox, "start"))
        end = instant(args.end if args.end is not None else field(mailbox, "end"))
        if start >= end:
            raise ValueError("the end must be later than the start")
        coverage, events, forwards = review(mailbox, start, end)
        cases = defaultdict(set)
        for _, _, case, kind in events:
            cases[case].add(kind)
        if args.check is not None:
            request = load_json(args.check)
            case, claim = field(request, "case"), field(request, "claim")
            if claim not in KINDS:
                raise ValueError(f"unknown claim: {claim}")
    except (OSError, ValueError, KeyError, OverflowError) as error:
        print(f"input error: {error}", file=sys.stderr)
        return 2

    if args.coverage:
        writer = csv.DictWriter(sys.stdout, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(coverage)
    elif args.check is not None:
        if claim not in cases.get(case, ()):
            print(f"UNSUPPORTED {case}: no original {claim} record in the reviewed window")
            return 1
        print(f"SUPPORTED {case}: original {claim} record in the reviewed window")
    else:
        write_report(zone, start, end, coverage, events, forwards, cases)
    return 0


if __name__ == "__main__":
    try:
        try:
            sys.exit(main())
        finally:
            # Flush even when argparse exits directly after printing help.
            sys.stdout.flush()
    except (OSError, UnicodeEncodeError, OverflowError) as error:
        # Closing also prevents a second failed flush at interpreter shutdown.
        with suppress(OSError):
            sys.stdout.close()
        print(f"output error: {error}", file=sys.stderr)
        sys.exit(2)
