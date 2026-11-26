# After-Hours Receptionist

**Demo with sample data.** A portfolio demo from [Gaps2Gains](https://gaps2gains.com) for established service business Owners who miss calls after hours and lose the job. The company in it, Ridgeline Garage Doors, is made up.

The receptionist answers when the office is closed. It says it is an AI assistant, finds out what is wrong with the garage door, offers a callback or a request for a time, and writes the Owner a call summary.

Three rules it does not break:

1. It says it is an AI assistant at the start of the call, and again if asked.
2. It never invents a price or a visit time. It only offers times it is handed, and words them as requests the team still has to confirm.
3. Anything it cannot answer is written down for the Owner, not guessed.

## Screenshots

Text simulation in the browser (not a real call). Desktop, then mobile.

![Desktop, after a sample call](docs/screenshots/desktop-call.png)

![Mobile, after a sample call](docs/screenshots/mobile-call.png)

More in [docs/screenshots](docs/screenshots): top of the page in light and dark, and full pages.

## What is upstream and what is new

**Upstream:** [LiveKit Agents](https://github.com/livekit/agents) (Apache 2.0) is the framework the live voice adapter in `agent/voice_agent.py` is written against. No upstream code is vendored. The `LICENSE` file is the unmodified upstream Apache 2.0 text, and `NOTICE` carries the upstream notice and credit.

**New in this repo:**

- `receptionist/logic.py`: the conversation logic, plain Python, standard library only. No voice, no network, no keys.
- `receptionist/data/rules.json`: all wording and matching patterns, shared by the Python and browser versions.
- `agent/voice_agent.py`: a thin LiveKit adapter. No language model writes the replies. Speech-to-text goes into the logic and its text is spoken as written.
- `web/`: the browser demo, with `logic.js` as a hand port of the same logic. No server.
- `tests/`: scripted-caller tests, plus a check that the browser port gives the same answers as Python.

## How to run

You need Python 3 and Node 20 or newer. Nothing else, no accounts, no keys.

```bash
# Tests (Python scripted callers, then browser-port parity)
npm test

# Try it in a terminal
python3 -m receptionist

# Build the static demo into dist/ and open it
npm run build
open dist/index.html          # works straight from disk
# or: npm run preview         # http://localhost:4180
```

Screenshots (optional, needs a one-time browser download):

```bash
npm install --ignore-scripts
npx playwright install chromium
npm run build && npm run screenshots
```

To change the company, hours, callback promise or open request times, edit `receptionist/data/sample_config.json`. An empty `slots` list means the receptionist offers a callback only.

## Status

Checked on 2026-11-06 on a Mac, Python 3.15, Node 24. An outside review of the first version found 22 problems in the conversation logic and the voice adapter. Those are fixed below, except where listed under Not fixed.

- **Tested:** the conversation logic, with 20 scripted callers (urgent job, price pusher, time pusher, safety emergency, "are you a person", refuses phone, hangs up, unknown questions, unclear answers, an injection attempt, non-ASCII names and addresses, a changed mind after the pick, a short phone number, a name never given). Every call is also checked for the AI disclosure, no price-like text, and no time that did not come from the config.
- **Tested:** 50 regression cases and 30 emergency checks, each written to fail on the first version. They cover stray digits and words not booking a slot, a changed mind being honored, broad emergency wording (trapped, gas, carbon monoxide, cannot breathe, fell, break-in) without false alarms on "fire door", names like José and 李雷, valid phone numbers surviving unrelated replies, and details given on an emergency turn being kept.
- **Tested:** the browser port gives identical replies and summaries to the Python version on all 20 callers, and runs the same 50 regression cases and 30 emergency checks (100 browser tests, 11 Python test methods). A throwaway comparison of 4,500 random calls, many with non-ASCII text, also matched exactly.
- **Tested:** the static build opened from disk and a sample call ran end to end, at desktop and mobile sizes in light and dark, with no horizontal scroll and no script errors (Playwright, Chromium). That check was done on the first version and not repeated after these fixes.
- **Not tested:** the live voice path (`agent/voice_agent.py`). It needs a LiveKit Cloud project, which this demo does not use. It was never run, never installed and never connected to a room. This round added saving the summary when the caller hangs up, an uninterruptible greeting and a silence prompt, all untested. Treat it as configuration to start from. `livekit-agents` currently requires Python 3.10 to 3.14, so it will not install on 3.15.
- **Not fixed:** the voice path asks once when a caller goes quiet, not repeatedly. Slot times carry no date, and the callback promise comes from the config, so an urgent Friday night call can still be told "next business day". Phone numbers spoken as words are not read, and a phone number run straight into a street number with no pause can be read as one number.
- **Not covered:** accents and speech-to-text errors, and callers who talk in a language other than English (names and street names with accents work, the wording and keywords are English only). The matching is keyword based, so unusual phrasing can be missed. When a name, phone number or address cannot be read after two or three tries, the call moves on and the summary says "Not given" instead of looping.
- The browser demo loads the Inter fonts from Google Fonts. Offline it falls back to system fonts.
