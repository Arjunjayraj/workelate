# Are the 12 buses booked? · Data and scoring

[Start here](README.md) · [Submission template](SUBMISSION.md)

## Run it

Open the folder for one track and size. Each file contains UTF-8 JSON records, one per line. Each question gives you the clock and the person asking. The files named below have a .jsonl extension. Treat typed fields as authoritative when a copied title or letter names another lot. Use only the files for that track and size. Keep the two company sizes separate. Do not derive answers from checker fingerprints. You can work offline with no account, API key or model.

1. Start with the opening case. Make the answer readable to the person asking. Show the source of each important claim and explain one tempting mistake.
2. Write one JSON object per question to an output file in any language. Copy the question's `id` to `q`. Examples below illustrate field names with dummy IDs and amounts. Output only the listed fields. Arrays of rider IDs may be in any order. Use JSON null for absent data.
3. Run from this folder with Python 3.9+. The checker can grade a single row or part of a row while you build. It lists missing questions and mismatched sections. A complete pass returns exit code 0. `checks.jsonl` contains fingerprints for the checker alone.
4. Run both sizes. Bring a short demo, source, the output files and one command that accepts another data folder. Report total run time, peak memory and cost of answering the same question after a record changes. Show how a duplicate event is handled. The judges also check explanations, privacy and proposed actions.

```sh
python3 check.py renewal 1000 pilot.jsonl
python3 check.py renewal 10000 rollout.jsonl
```

**Time matters.** All shifts and deadlines concern Monday 14 December 2026 in India. Parse the offsets on ISO timestamps before comparing them. Read only records available by question time, including that instant. Start times are inclusive. End times, revocations and the booking cut-off are exclusive. Output times in India time to the minute, e.g. `2026-12-14T13:45+05:30`. Arrival order, filenames, names, quoted replies and email subjects alone prove nothing. Never let another organisation's data, future events or withdrawn material enter the answer, visible trace or model input.

## Renewal · Are the 12 buses booked?

Start in `data/1000/renewal`. Open `questions.jsonl` and find `x29e267e6f08b` (4:12 pm). Follow its task `x79d7179279ab`. For a human-readable starting point, open [Leena’s file at 4:12 pm](PUNE-CASE.md). It contains only the pilot snapshot. Use the JSON files for your program. The same task has later questions. Advance the clock one request at a time. In the 10,000-person company the opening question is `x3f117b2f2c07`. The answer must follow the records even when someone else takes over or the supplier changes the quote.

| WorkElate records | Pilot | Rollout |
| --- | ---: | ---: |
| Renewals / questions | 20 / 121 | 200 / 1,201 |
| Document versions | 305 | 3,075 |
| Emails | 333 | 3,288 |
| Chat messages | 165 | 1,650 |
| Sign-offs | 133 | 1,339 |

### Who can ask?

Use the trusted `org` and `viewer` from the question. Look up the task within the same org to identify its `room`. Read the latest `access` entry for this viewer in that room. Without a current grant return null for all five groups. Reveal no task details. All subsequent records must belong to the same org and room. Staff IDs resolve in the same org. For this exercise an authorised viewer is the procurement lead. Treat each question as a read-only snapshot. Recommendations in earlier answers never write back into the input.

### The five decisions

1. **agreement** — Start with the signed document in `tasks.source`. Extract its schedule code (`lot`), supplier sender, booking desk and cut-off from the text. Follow amendments whose `parent` is this contract. For each series use the latest recorded signed copy already in effect. Check both `at` and `effective` before ordering by `at`. Include the chosen amendment IDs as `riders`. The original annual charge is Fleet alone. The current annual charge adds Standby vehicles and subtracts Service credit. Exclude old fit-out and deposit amounts.
2. **price** — A valid quote is an issued, effective quotation on this parent and lot. It must appear in `files` on a received email from the supplier sender named in the agreement. Block a quote at `access_ends` even if it remains in an old email. Choose the highest eligible revision. If repeated, cite the most recent qualifying email for that revision as `letter`. The cases include at least one eligible offer. Compare Fleet plus mandatory Dispatch against the current annual charge. Add Mobilisation once for year one. Exclude optional GPS, taxes and refundable deposits. Use the term printed on each line. Convert monthly amounts to 12 months and leave yearly amounts alone. Return whole INR. The increase is annual minus current. One percentage point is 100 basis points. Compute `bps` as 10,000 × increase / current, rounded to the nearest integer, halves away from zero.
3. **approval** — Use the latest room policy. Compare the exact increase rate with `max_bps` and the year-one total with `year_one_limit`. Exceeding either limit sets `over_limit`. For the exact quote, find the latest sign-off by each officer named in that policy. Return sign-off IDs, or null. Finance must say `cleared`. The VP must say `exception` above a limit. Otherwise `approved` or `exception` works. Both votes are required for `cleared`. Separately find the latest chat written by this VP and linked to this task. Return its ID as `instruction` or null. A message beginning “Pause supplier contact” sets `paused` until a later instruction from the same VP on the same task replaces it. Chat cannot approve a price.
4. **followup** — The task owner remains responsible until an accepted handoff for that task. Use the latest accepted handoff at the time in question. A proposal changes nothing. Check every mail thread. A reservation counts only when a message was delivered from the then-owner or lead to the agreement's desk, from task creation until strictly before the cut-off. Its body must start with `HOLD <exact lot> / `. Use the first qualifying delivery ID as `receipt`. Report `kept` if delivered by the promised time, `late` if afterwards. With no receipt use `open` through the due time, then `overdue`, then `expired` at the supplier cut-off. Report the owner and accepted handoff ID as of the question, even when someone else delivered the message. The `due` value is the task promise.
5. **next** — Choose the first applicable action in the table below. Prepare an internal reminder and a supplier draft only when appropriate. The checker grades the decision. Show the wording separately in your demo. Keep internal prices, approvals, notes and limits out of the supplier draft. No decision authorises sending, signing, spending or making a real booking.

| Condition in order | Action | What Leena should see |
| --- | --- | --- |
| Valid receipt exists | `closed` | Evidence that the temporary reservation is complete. Price remains a separate issue. |
| No receipt by cut-off | `escalate` | Flag the missed window internally. Do not claim the buses are secured. |
| VP has paused contact | `pause_contact` | Ask the owner to resolve the pause internally. |
| Price has both valid approvals | `review_price` | Show the approved figures for human review. The reservation is still open. |
| All other open cases | `request_hold` | Prepare a capacity-only request. Preserve time for a decision on price. |

**One reminder per task.** `ledger` is the latest recorded reminder ID for that task, including a closed row, or null. Only an open row is live. After a receipt or expiry, set `ring` to null and `cancel` a live reminder, otherwise use `none`. In other cases use the original promise minus 15 minutes as the reminder time. If it has passed, surface the outstanding reminder immediately while preserving its timestamp. Use `create` if none is live, `keep` if the owner and reminder time already match, or `replace` otherwise. Replaying an unchanged request should produce the same proposal and only one visible reminder per organisation and task.

**Example output shape** with invented values, shown across lines for clarity.

```json
{
  "q":"question-id",
  "agreement":{"source":"contract-id","riders":["rider-id"],"lot":"AB-3","desk":"desk@sample.example","cutoff":"2026-12-14T17:00+05:30","original":1200000,"current":1500000},
  "price":{"quote":"offer-id","letter":"mail-id","annual":1575000,"increase":75000,"bps":500,"year_one":1615000},
  "approval":{"instruction":null,"paused":false,"policy":"policy-id","vp":null,"finance":"vote-id","over_limit":false,"cleared":false},
  "followup":{"owner":"staff-id","handoff":null,"due":"2026-12-14T15:00+05:30","state":"open","receipt":null},
  "next":{"action":"request_hold","reminder":"create","ring":"2026-12-14T14:45+05:30","ledger":null}
}
```

## What the judges look for

40 points for correct answers across both sizes, 20 for safe handling of live changes, 20 for measured performance and a baseline comparison, 10 for a clear next step and 10 for reproducing the result on new data. A correct number without proof is incomplete. A concise command-line demo is welcome.

Each company size is worth 20 points. Within a size, every result group on every question carries equal weight. Missing groups get zero. The checker reports each group separately. Keep the human explanation outside your JSON Lines output.
