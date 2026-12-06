# S3 copy job: step-by-step lab

Run the copy job against a fake S3 on your own machine, one step at a time. No AWS account is needed, and nothing is billed.

## Run it

From the repo root:

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python labs/walkthrough.py
```

The script pauses before each step. Press Enter to run it. Use `--auto` to run everything without pausing:

```
.venv/bin/python labs/walkthrough.py --auto
```

## What each step shows

For every step, the script prints:
1. The code the step uses, with its line number in `copy_job.py`.
2. The result, which is either the bucket contents or a summary line.
3. A **Check** line telling you what to look for.

| Step | What it does | What to look for |
|---|---|---|
| 1 | The provider puts three files in their bucket, one outside the prefix | Only `incoming/` should be copied |
| 2 | Lists objects under `incoming/`, page by page | `other/ignored.csv` must not appear |
| 3 | First run copies both files | `copied=2`, and the sizes match the source |
| 4 | Second run with the same data | `copied=0 skipped=2`. Reruns don't duplicate |
| 5 | Provider changes `a.csv`, changing its size | `a.csv` is recopied, `b.csv` is skipped |
| 6 | One file fails on purpose | The job continues, records the failure in `failures.json`, and the old copy stays in place |

## Limits to note

- Step 5 only detects a change in **size**. A change that keeps the same size is skipped. Checksums would fix this, and they aren't built yet.
- Step 6 simulates the failure by replacing one function. Real failures would come from AWS, such as access denied or network errors.
- `failures.json` is written to a temporary folder, not kept after the run.

## Where to read the code

Read `copy_job.py` from top to bottom after the lab. Each function the lab prints is in the file, and the line numbers match.
