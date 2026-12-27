---
name: minipavi-release
description: Use when a new MiniPavi release comes out (ludosevilla/minipavi), or when the owner asks whether docker-minipavi, minitel-template or nlhomme-minitel are still compatible with upstream MiniPavi, its gateway or its Minitel emulator, or which new upstream features the site.yaml engine could offer.
---

# Reviewing a MiniPavi release

You review what changed in MiniPavi between two releases, then write ONE report for the owner.
The script `review.py`, in this skill's directory, does the mechanical work and keeps your notes.
Each of its answers ends with the next command to run.

In every command below, replace `SKILL` with the full path of this skill's directory.

## Steps

Do them in order. Run one command at a time and read its output before the next one.

1. Run `python3 SKILL/review.py start`
   - To review a past range: `python3 SKILL/review.py start OLD NEW`
   - If it prints "Nothing new", tell the owner and stop.

2. Run `python3 SKILL/review.py next`. It prints one part of the differences and a question.
   Answer with `python3 SKILL/review.py note 'your answer'`. This saves the note and prints the next part.
   Repeat until it says all parts are noted.
   - A note is 1 to 5 sentences: what changed, the exact names, the risk.
   - Lines starting with `+` are new, `-` are removed. A name present in both was only moved: it is not new.
   - Write only what the lines show. If you are not sure, write "not sure: ...".
   - Put the note between single quotes, and use no apostrophe inside it.

3. Run `python3 SKILL/review.py checks`. It takes several minutes: wait for it, with no timeout.
   - A FAIL is a result, not a task: read the end of its log with `tail -n 30`, report it, fix nothing.
   - NOT RUN means the image did not build: that check proves nothing, say so.

4. Run `python3 SKILL/review.py report`. It prints the facts, the checks and all your notes.

5. For each new feature in your notes, search the site documentation for it:
   `grep -ril 'WORD' ~/git/minitel/nicolas/minitel-template/documentation`
   Read what it finds before answering "yes" in the report.

6. Write the report below as your answer, then STOP.

## The report

Use plain words: the owner is a DevOps engineer, not a programmer.
Use exactly these sections, in this order, and fill in every one.
Write the real version numbers in place of OLD and NEW.

```
# MiniPavi OLD -> NEW

## Verdict
One or two sentences. Never write only "compatible": say what the checks prove and what they do not.

## What changed
| Change | Where | Risk | Covered by a check? |

## Client library
Copy the FACTS. If it changed: propose updating src/engine/MiniPaviCli.php in both sites
(nlhomme-minitel keeps its two address lines).

## Emulator drawing
Copy the FACT. If YES: "You must look at the showcase on staging, no automated test can judge this."

## New features a service could use
| Feature | Exact name | Usable from site.yaml today? | Name in the client library? |

## docker-minipavi
New settings that would need a variable, and the results of test.sh.

## Checks
Copy every PASS, FAIL and NOT RUN line.

## Not verified
Always: how the screens look, a real websocket connection, WebMedia playback, a real phone call.
Add everything you were not sure of.

## Your decision
Which features do you want? For the latest release only: may I record NEW as reviewed?
```

## After the report

- The owner agrees to record it: run `python3 SKILL/review.py done`. Never run it before.
  It refuses if a part is not noted, if the checks have not run, or if NEW is not newer: tell the owner what it prints.
- The owner picks features: propose a plan and wait for approval. A feature is done when it is in the
  engine, `showcase.yaml`, `documentation/` and the tests, in both sites, on a branch, and the owner
  has seen it on staging.

## Rules

- Until the owner answers the report, change no file, commit nothing, deploy nothing.
- Never touch Coolify or the `minitel-staging` container.
- Never use `git diff` yourself: its output is shortened here. Only `review.py` shows everything.
- Never rely on the release notes: they have hidden features before.
- Lost, or the conversation was summarized? Run `python3 SKILL/review.py next`: it knows where you are.
