# Are the 12 buses booked?

[![Architecture diagram](https://gitdiagram.com/diagram-badge.svg)](https://gitdiagram.com/arjunjayraj/workelate?utm_source=readme&utm_medium=badge)

At 4:12 pm, Leena has 48 minutes to keep 12 buses for the Pune night shift. Arjun promised to follow up, someone wrote “Done”, and the VP thinks the new price is too high. Can Leena tell the plant manager the buses are booked?

Build an assistant that finds the agreement, calculates the real increase, checks who approved which version, tracks the missed promise and prepares the next action. Explain what Leena can do about the buses separately from what she can agree to pay.

**Start with the [three-page story](WorkElate-The-5pm-Decision.pdf)** or its [text version](STORY.md). Read [Leena’s evidence at 4:12 pm](PUNE-CASE.md), then use the [data guide](GUIDE.md) for the five result groups. The reading copy covers one moment. The full dataset contains later records and many other renewals.

**First milestone** — Answer pilot question `x29e267e6f08b`. Name the owner, cite a record that settles the question and explain why one tempting piece of evidence could mislead Leena. Advance to 5:01 pm, showing each change of responsibility, price or delivery. Replay a request twice. Keep all messages and reminders in the simulation.

## Run your first case

Use any language. The optional starter and checker need Python 3.9 or later with no extra packages. All records and organisations are fictional. Work offline. Keep each company size separate.

From this folder, check that the pilot files are readable.

```sh
python3 starter.py data/1000/renewal --inspect
```

Implement `prepare` and `answer` in `starter.py` or use your own program. Read the input files listed there and follow [the output format](GUIDE.md). The starter deliberately writes only question IDs until you implement it. The checker should report zero points on that first run.

```sh
python3 starter.py data/1000/renewal > pilot.jsonl
python3 check.py renewal 1000 pilot.jsonl
python3 starter.py data/10000/renewal > rollout.jsonl
python3 check.py renewal 10000 rollout.jsonl
```

## Bring to the demo

Submit your code, `pilot.jsonl`, `rollout.jsonl` and a completed [submission note](SUBMISSION.md). Include one command that accepts a fresh folder of input files. The judges will run a changed case. Measure time and peak memory on the same machine at both sizes. Show the evidence behind one answer and how you handle a duplicate event.

A terminal demo is fine. Simulate every action. Never send messages, place orders or create real reminders.
