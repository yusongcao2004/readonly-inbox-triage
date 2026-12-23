# Worked review

The four pages contain nine records. Five originals and two forwards fall inside the window. The draft at the exact start counts. The acceptance one second before the start and the dispatch at the exact end fall outside it. The archive was not supplied.

| Case | What I would report | Evidence |
| --- | --- | --- |
| lamp | Draft recorded, request accepted, dispatch recorded | `lamp-note`, `lamp-receipt`, `lamp-dispatch` |
| parcel | Request accepted. Leave sending unconfirmed. | `parcel-receipt` |
| shelf | Draft recorded. Leave acceptance and sending unconfirmed. | `shelf-note` |

The lamp receipt is stamped 02:20 at +02:00 (00:20 UTC). The dispatch is stamped 02:20 at +01:00 (01:20 UTC). One hour elapsed. The inbox copy `copy-lamp` points to that same dispatch.

The wrong claim asks whether the parcel was sent. The record `copy-parcel` appears in the sent folder, but its source is `parcel-receipt`, an acceptance. The check returns status 1. A claim of `accepted` for the same case returns status 0. A broken page chain or an invalid claim type returns status 2.

In [coverage.csv](coverage.csv), `records` counts all rows on the pages visited. `in_window` counts rows by their own timestamps, including copies. `originals` and `forwards` split that count. A missing folder has zero pages. A supplied folder containing one empty page has one page and zero records.
