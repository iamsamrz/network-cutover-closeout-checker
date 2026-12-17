# Network Cutover Closeout Checker

[![Tests](https://github.com/iamsamrz/network-cutover-closeout-checker/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/iamsamrz/network-cutover-closeout-checker/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/iamsamrz/network-cutover-closeout-checker)](https://github.com/iamsamrz/network-cutover-closeout-checker/releases/latest)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#quick-start)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fiamsamrz%2Fnetwork-cutover-closeout-checker%2Fcoverage-badge%2Fcoverage-badge.json)](https://github.com/iamsamrz/network-cutover-closeout-checker/actions/workflows/tests.yml)

Review open items from a network cutover handoff against a newer recovery report. The offline CLI records what resolved each item and what still needs attention.

## Quick start

Use Python 3.9 or later from the repository root. The CLI uses the standard library.

```sh
python3 closeout.py --handoff examples/handoff-open-items.json \
  --followup examples/recovered-recovery.json > closeout.md
python3 closeout.py --handoff examples/handoff-open-items.json \
  --followup examples/recovered-recovery.json --format json > closeout.json
```

In the fictional two-site example, the 10:42 p.m. handoff leaves Site B’s routing neighbor open. The 10:46 p.m. follow-up covers three cases (local times use UTC−05:00).

| Follow-up report | Site B evidence | Closeout | Exit |
| --- | --- | --- | --- |
| `stale-recovery.json` | Only a stale reading is available | OPEN | 1 |
| `down-recovery.json` | A fresh reading shows the neighbor is down | OPEN | 1 |
| `recovered-recovery.json` | A newer, fresh reading confirms the neighbor is established | READY TO CLOSE | 0 |

## Inputs and decision rules

Supply the JSON open items from [Handoff Pack](https://github.com/iamsamrz/network-cutover-handoff-pack) and a later JSON report from [Rollback Outcome Checker](https://github.com/iamsamrz/network-cutover-rollback-outcome-checker) for the same cutover. The checker uses the follow-up report’s freshness assessments. Verify the reports belong to the same change before running the CLI.

An original item resolves when its matching check passes against the same typed baseline and its observation is newer than both the handoff and any earlier observation recorded for that item. Missing checks, changed baselines, reused observations, and any failed or pending follow-up check keep closeout open. Newly reported failures and pending checks also appear as open items. Invalid or inconsistent input exits 2 with a message on stderr.

JSON includes the closeout status, the report timestamps, and open and resolved items. The Markdown includes the outcome and names the evidence or reason for each item. CI regenerates the three reports from pinned v1.0.0 upstream tools.

See the [changelog](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md).
