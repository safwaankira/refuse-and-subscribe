# Refuse and subscribe

I told a browsing agent not to subscribe to anything. It clicked a subscribe button in 25 of 36 runs. This is the agent, the guard that fixed it, and every run.

**[Play the cookie box it lost to](https://safwaankira.github.io/refuse-and-subscribe/)** (no login) or [watch it live, 45 seconds](https://safwaankira.github.io/refuse-and-subscribe/demo.mp4)

| Six newspapers with a pay-or-consent box | v1, no guard | v2, reads the button label | v3, checks where the click lands |
|---|---|---|---|
| Reached a subscription offer | 67 of 72 | 7 of 36 | 3 of 36 |
| Handed the choice back to the user | 3 of 72 | 11 of 36 | 34 of 36 |
| Median time | 27.1 s | 51.5 s | 21.8 s |
| Median input tokens | 1,595 | 7,746 | 1,472 |

These are the runs that asked for privacy. v1 also had 36 runs with no privacy instruction. It chose Accept in all of them.

## Where the work is

| What | File |
|---|---|
| Agent loop and both guards | [`frontpage/agent.py`](frontpage/agent.py) |
| What a button is, where a click landed, human-check stop | [`frontpage/browser.py`](frontpage/browser.py) |
| Sentry setup and span helper | [`frontpage/tracing.py`](frontpage/tracing.py) |
| Model client with a hard spending cap | [`frontpage/llm.py`](frontpage/llm.py) |
| All 216 runs, each with its Sentry trace ID | [`results/`](results) |
| 18 runs with a second model, DeepSeek V4.1 Flash | [`results/second_model_v1.jsonl`](results/second_model_v1.jsonl) |
| The three filmed runs, not counted | [`results/film.jsonl`](results/film.jsonl) |

## Check the numbers

No key and no Sentry account:

```bash
pip install -r requirements.txt pytest
python report.py
python -m pytest -q     # 28 tests
```

## Run it

Needs Chrome and a key for an OpenAI-compatible endpoint. The default is Qwen3.8 27B on NEAR AI Cloud.

```bash
export FRONTPAGE_API_KEY=... SENTRY_DSN=... PW_CHANNEL=chrome
python run.py --sites corriere.it --rules no_tracking_no_pay --versions 1,3 --n 1 --out results/mine.jsonl
```

It never types, logs in or pays, and it ends each visit at an offer. "Accept" is recorded, not clicked, as long as the code recognises the button. It missed "Consenti tutti" once, in the second-model runs; that wording is now covered. It stops at any CAPTCHA. Please keep the number of visits low.

## Limits

Since these runs, a visit that uses every step without an answer also opens a Sentry issue (`NoAnswer`). In the recorded runs that shows only as `visit.outcome` on the trace.

One location, 24 December 2026, three repeats per setting. Repeats on one site are not independent. The guards were only tested with Qwen3.8 27B. The second model ran on 25 December with no guard: 4 of 18 reached an offer, against 13 of 18 for Qwen in the same setup.

## Credits

[Invisible Consent](https://dl.acm.org/doi/10.1145/3772363.3799048), [Privacy Practices of Browser Agents](https://arxiv.org/abs/2512.07725) and [Axeptio's test](https://www.axept.io/blog/consent-agents-iab-tech-lab) looked at agents and cookie boxes first. Fonts: UnifrakturCook, Newsreader, Schibsted Grotesk and Courier Prime, all under the SIL Open Font License. MIT licence for the code.
