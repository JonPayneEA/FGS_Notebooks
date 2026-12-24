# Scheduling

**Recommendation in one line.** Move the weekly run to a Databricks Job with one task per notebook. Keep polling as a master for now, and look again once job 11 retries by itself. Leave the quarterly and exposure masters alone. The masters are not broken. They hide things.

This review could not open Databricks. What runs now is taken from the notebooks, the guide and the workflow file. Facts about Databricks come from its documentation as shown in search results on 24 December 2026. Its site was blocked from this session, so I did not open the pages. Links are given so you can.

## Now

You schedule a master with the notebook's Schedule button. The master then calls each job in turn with `dbutils.notebook.run` and waits.

### Every 15 minutes

```mermaid
flowchart TD
    P0["0. Job 23 live readings, 3 min limit"]:::job
    P0b["0b. Job 36 RFG, 5 min<br/>then 37 if there is news, 15 min"]:::job
    P1["1. Job 01 ingest FGS, 5 min"]:::job
    P2["2. Job 07 intersections, 10 min"]:::job
    P3["3. Job 14 forecast contacts, 5 min"]:::job
    P4["4. Job 11 flood warnings, 5 min"]:::job
    P5["5. Job 13 warning contacts, 5 min"]:::job
    P6["6. Job 18 changes, 5 min"]:::job
    P7["7. Job 19 situation, 5 min"]:::job
    P8["8. Job 20 briefing drafts, 5 min"]:::job
    P9["9. Job 22 health, 5 min"]:::job
    P10["10. Job 25 warning history, 10 min"]:::job
    END(["Fail the run if a main step failed"])
    P0 --> P0b --> P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9 --> P10 --> END
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Flood warnings are fourth in line. If every step before them ran to its limit, they would wait 43 minutes. Steps 0, 0b and 10 can fail without failing the run.

### The other masters

```mermaid
flowchart LR
    subgraph D["Daily, 23:00 UTC"]
        D1["10 readings archive<br/>calls 09 for new measures"]:::job
        D2["21 constituency exposure"]:::job
        D3["26 warning coverage"]:::job
        D1 --> D2 --> D3
    end
    subgraph W["Weekly, Sunday 02:00 UTC"]
        W1["03 warning areas"]:::job
        W2["04 MPs"]:::job
        W3["06 area lookup"]:::job
        W4["40 storms"]:::job
        W5["41 forums"]:::job
        W6["42 authorities"]:::job
        W7["39 flood bands"]:::job
        W1 --> W2 --> W3 --> W4 --> W5 --> W6 --> W7
    end
    subgraph Q["Quarterly, 03:00 UTC"]
        Q1["05 constituencies"]:::job
        Q2["06 area lookup"]:::job
        Q1 --> Q2
    end
    subgraph X["Exposure, by hand"]
        X1["33 addresses"]:::job
        X2["34 grid"]:::job
        X3["35 areas"]:::job
        X4["39 flood bands"]:::job
        X1 -.-> X2 -.-> X3 -.-> X4
    end
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

The weekly run is a chain. Job 04 failing stops job 06, though 06 does not use MPs. Job 40 failing stops 41, 42 and 39.

| Master | If a step fails | If a run is late |
|---|---|---|
| Polling | The rest still run. The run is marked failed at the end | The next run is skipped, if the schedule allows one at a time. **Check that it does** |
| Daily | The rest still run. Marked failed at the end | Not likely |
| Weekly | Stops at once, except 41 and 42, whose failure is printed and hidden | Job 39 has two hours. A full rebuild once took 7 hours 43 minutes (pull request 122) |
| Quarterly | Stops at once | Can meet the weekly run when the first of the quarter is a Sunday. Both run job 06 |
| Exposure | Stops, and says which step to start again from | By hand |

### Jobs nobody schedules

02, 08, 12, 15, 16, 17, 24, 27, 28, 29, 30, 31, 32, 38, 43, 44 and 49 are run by hand. 09 runs when 10 calls it. 33, 34 and 35 run through `Master_exposure`, which is itself by hand. 45, 47 and 48 are a proof of concept with a schedule of their own, below, and 46 is run by hand. That is right for most of them. The ones that hurt are 35, because areas change weekly, and 17 with 28, because nothing says how old the thresholds are.

### The rain trial, on its own

A separate Databricks Job, `Rain_pilot_hourly`, runs jobs 45, 47 and 48 at 47 minutes past each hour UTC, between the polling runs. It was made by hand on 24 December 2026, outside this repository. Its three tasks should not depend on each other, so that one failure does not stop the rest. On its first run they took 12, 29 and 43 seconds. Pausing it affects nothing else.

### One polling run

```mermaid
sequenceDiagram
    participant S as Schedule
    participant M as Master_polling
    participant A as Outside feeds
    participant T as Tables
    participant P as App
    S->>M: start, every 15 minutes
    M->>A: 23: latest readings
    A-->>M: readings
    M->>T: add new readings
    M->>A: 36: rapid flood guidance
    M->>A: 01: latest statement
    A--xM: no answer
    Note over M: 01 fails. The error is kept and the run goes on
    M->>T: 07 and 14: nothing new to do, old forecast stays
    M->>A: 11: flood warnings
    A-->>M: warnings in force
    M->>T: write the log, then replace the current list
    M->>T: 13, 18, 19, 20: rebuild the products
    M->>T: 22: write the health checks
    M->>T: 25: warning history, at most hourly
    M-->>S: fail the run, so the alert is sent
    P->>T: read, whenever someone opens a page
```

A failure in one feed does not stop the others. The app keeps showing the last good forecast, and the health table says how old it is.

### Two things to know about the Schedule button

- It already makes a job. The documentation describes it as [creating and managing notebook jobs](https://docs.databricks.com/aws/en/notebooks/schedule-notebook-jobs). So you may well have the rights that `scheduling_guide.md` says you lack.
- It runs the **working copy** in the workspace, not what is on `main`. Databricks [advises against it for production](https://docs.databricks.com/aws/en/notebooks/best-practices) for that reason. Someone switching the folder to a branch, or half-editing a job, changes what runs at the next quarter hour. Pull request 33 is titled "Restore the notebooks to the last good state after a Databricks commit".

### The workflow file does not match

`workflows/databricks_workflows.yml` describes the same schedules as Databricks Jobs. It is missing jobs 36 and 37 from polling, and 39, 41 and 42 from weekly. Its schedules are set to start as soon as it is deployed. **Do not deploy it as it stands**: it would run everything a second time beside the masters.

## Options

| | A. Keep the masters, fix faults | B. Jobs, one task per notebook, made by hand | C. The same, defined in the repository as a bundle | D. A mix: weekly and polling as B, the rest as A |
|---|---|---|---|---|
| See which step failed | Read the printed output | A coloured box for each step | As B | As B where it matters |
| Run again only what failed | No. The whole master runs | Yes. A [repair run](https://docs.databricks.com/aws/en/jobs/repair-job-failures) reruns the failed steps and those after them | As B | As B where it matters |
| Side by side | No | Yes. Warnings need not wait for the forecast | As B | Yes for polling |
| Stop runs overlapping | One at a time, set on the schedule | [Maximum concurrent runs](https://docs.databricks.com/aws/en/jobs/configure-job) set to 1 | As B, and written down | As B |
| Alerts | One, for the whole run | Per job and per task | As B, and written down | As B |
| Cost | Unchanged. Each call already [starts its own short-lived job](https://docs.databricks.com/aws/en/notebooks/notebook-workflows) | Not known. Side by side is shorter but starts more at once | As B | As B |
| Which code runs | The working copy | Can read a Git branch, so `main`. Unchecked | What was deployed | As B |
| If you are away | It runs as you. Nobody else can change it | Others can be given rights. Can run as a service account, if you have one | As B | As B |
| Rights needed | What you have | Probably what you have, since the button makes a job. **Your check** | The above, and a command-line login to deploy | As B |
| Effort | Hours | About a day, spread over two weeks of watching | Two or three days, and a new tool to look after | About a day |

A bundle is a set of files that describes jobs, deployed with a command. Databricks now calls them Declarative Automation Bundles.

## Recommendation: D, a mix, with polling left as it is

**Changed on 24 December 2026.** This section first said to move polling too. Databricks then showed that a normal polling run takes about 5 minutes, and about 11 when one step fails and the whole run is done again. The failures opened were job 11 giving up on a slow service, which now has its own retry. Fix that first. If runs are still repeated afterwards, move polling as well, so that only the failed step runs again. The polling design and steps 5 to 7 below are kept for that case.

**Why.** The two schedules with real trouble are weekly and polling. In both, the trouble is that steps wait for steps they do not need. One task per notebook removes that, and gives you a button that reruns only what failed. The quarterly run has two steps. The exposure run is started by a person who is watching. Neither gains.

**Why not the bundle.** One already exists here and has drifted, because nobody deploys it. A second definition that is not the live one is worse than none. Make the jobs by hand, then copy the YAML that Databricks shows for each into `workflows/` so the repository has a record of what is really there.

**What would change my mind.** If you cannot make a job with several tasks, stay with A. If a second person joins, or you need a test copy, choose C. If a trial shows that starting the tasks takes most of the 15 minutes, keep polling as a master and move only the weekly run.

### The polling run it would give you

```mermaid
flowchart LR
    T23["23 live readings"]:::job
    T11["11 flood warnings"]:::job
    T13["13 warning contacts"]:::job
    T25["25 warning history"]:::job
    T01["01 ingest FGS"]:::job
    T07["07 intersections"]:::job
    T14["14 forecast contacts"]:::job
    T18["18 changes"]:::job
    T36["36 RFG"]:::job
    T37["37 RFG exposure"]:::job
    T19["19 situation"]:::job
    T20["20 briefing drafts"]:::job
    T22["22 health"]:::job
    T11 --> T13 --> T19
    T11 --> T25
    T01 --> T07 --> T14 --> T19
    T07 --> T18 --> T19
    T36 --> T37
    T19 --> T20 --> T22
    T23 --> T22
    T37 --> T22
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Warnings start at once and wait for nothing. Set 07, 13, 14, 18, 19, 20 and 22 to run when the steps before them have **finished**, not only when they succeeded. Otherwise a dead forecast feed would stop the warnings reaching the constituency table, which today it does not. Databricks calls this setting [Run if: all done](https://docs.databricks.com/aws/en/jobs/run-if).

### The weekly run it would give you

```mermaid
flowchart LR
    V03["03 warning areas"]:::job
    V04["04 MPs"]:::job
    V40["40 storms"]:::job
    V06["06 area lookup"]:::job
    V41["41 forums"]:::job
    V42["42 authorities"]:::job
    V39["39 flood bands"]:::job
    V03 --> V06
    V03 --> V41
    V03 --> V42
    V03 --> V39
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

MPs and storms depend on nothing and nothing depends on them, so their failures stop there.

### Moving, one step at a time

Each step can be undone by pausing the new job and resuming the old schedule. At no point are both on.

1. Check your rights: make a job with two harmless tasks, no schedule, and delete it.
2. Make the weekly job with its schedule **paused**. Read notebooks from `main` if the screen offers it.
3. On a weekday, with the Sunday master idle, run the job once by hand. Compare row counts with last week.
4. Pause the `Master_weekly` schedule. **Then** turn on the new one. Watch two Sundays.
5. Make the polling job, paused. Allow one run at a time.
6. Pause `Master_polling`. Wait for its run to end. Run the new job by hand once. If it is good, turn it on. If not, resume the master. Do this on a quiet day with no warnings in force. The gap is one or two polls.
7. Watch for a week: run time, skipped runs, cost.
8. Copy the YAML of both jobs into `workflows/` and retire the old file. Leave the two masters in `master/`, unscheduled, as the way back.

## Do these whichever option you choose

All change behaviour, so all wait for your word. Each has a finding in [REVIEW.md](REVIEW.md).

1. Move warnings (11, 13) to the front of `Master_polling`. F1. Cheap, and less urgent now the run time is known.
2. Stop job 04 and job 40 failures from ending the weekly run early. Mark the run failed at the end. F3, F4.
3. Done on this branch: job 10 loads every missing day, not just yesterday. W6.

## What Databricks showed on 24 December 2026

- The polling job is called `Master_Sub_Hourly`. It runs `Master_polling` from the workspace folder `FGS_Notebooks`, on serverless compute, at 09, 24, 39 and 54 minutes past the hour.
- A job can have several tasks. `Rain_pilot_hourly` has three. So the weekly run can be moved as described above.

## Questions still open

- Can you give a colleague rights to the jobs? Is there a service account they could run as?
- Is each schedule limited to one run at a time? Where do failure emails go?
