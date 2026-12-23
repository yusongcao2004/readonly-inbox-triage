# Readonly inbox triage

English · [简体中文](README.zh-CN.md) · [Deutsch](README.de.md)

I use this command to check what a local JSON mailbox shows about a case. In the sample, a forwarded acceptance receipt appears in the sent folder. I can verify acceptance from the original receipt. To verify sending, I look for an original sent record. All examples are synthetic.

## Run the review

I tested the commands with Python 3.9.6 and 3.14.6 on macOS, using the standard library and local time zone data for `Europe/Berlin`. I run the examples from the repository root.

```sh
python3 triage.py mock-mailbox.json
python3 triage.py mock-mailbox.json --coverage
```

The first command follows each folder's page cursors. It lists the original events in time order, followed by the forwarded copies and a summary for each case. Each forward points to the original record's ID, so a copy can appear several pages before its source. A copy whose original is missing or outside the window contributes no evidence.

The second command reproduces `coverage.csv`. The default window includes both occurrences of 02:20 when the clocks go back. I can select only the second hour by giving the UTC offset at each boundary. The start is included and the end is excluded. I use a date and time as shown below, with `Z` for UTC or a signed offset. Fractional seconds can have one to six digits.

```sh
python3 triage.py mock-mailbox.json --start 2026-10-25T02:00:00+01:00 --end 2026-10-25T03:00:00+01:00
```

## Check a mistaken conclusion

```sh
python3 triage.py mock-mailbox.json --check examples/wrong-claim.json
```

This command intentionally exits with status 1 and prints the following diagnostic.

```text
UNSUPPORTED parcel: no original sent record in the reviewed window
```

The parcel has an acceptance receipt in the inbox. The copy in the sent folder points back to that receipt. The lamp case shows what a supported sent claim looks like. I recorded the evidence for each case in [expected-actions.md](expected-actions.md) and the questions I use to review it in [prompts.md](prompts.md).

I get status 0 for a supported claim and status 2 for an input error. I use UTF-8 JSON with unique keys and printable labels so each record fits on one report line.

## Run the tests

```sh
./tests/run.sh
```

I run the tests with a POSIX shell. The runner uses `python3` by default. I can set `PYTHON` to an interpreter path. The application and tests run offline.

## Limits

I gave the fixture explicit record IDs, forward links, and event labels. The command cannot infer those from message text. It reads local files and writes its report to standard output. Review prompts do not restrict access permissions.

I have only checked synthetic snapshots. I have not verified this against a mail service or a changing mailbox. The sample omits the archive, so a missing event is a gap in the reviewed evidence. An original sent record cannot establish delivery or reading.
