# tabletop

A tabletop exercise is a meeting where a team talks through a pretend incident: who notices, who decides, who tells whom. Writing a scenario that mentions your own systems takes time, so small teams often skip it.

tabletop builds one from a short JSON description of what you run. You get a single HTML page the facilitator can open offline, or a Markdown or JSON version. It needs Python 3.9 or newer, has no dependencies and makes no network requests.

## Install and run

```bash
pip install git+https://github.com/0xM44k/tabletop
git clone https://github.com/0xM44k/tabletop && cd tabletop    # for the example model

tabletop list examples/acme.json
tabletop generate examples/acme.json --scenario ransomware -o ransomware.html
tabletop generate examples/acme.json --scenario identity --format md -o identity.md
```

`list` tells you which scenarios make sense for your model:

```text
yes ransomware        Encrypted files on a core system, spreading to its dependants, with a data-theft threat.
yes identity          Stolen credentials and MFA fatigue lead to an administrator account being used.
yes web-exfil         A public service is abused to read data it should not expose.
yes secret-leak       A live access key is found in a public repository.
yes vendor            A supplier announces a breach that may include your data or access.
yes storage-exposure  A storage location holding sensitive data is found readable by anyone.
yes ddos              A public service becomes unreachable under a flood of requests, possibly with an extortion demand.
```

Each scenario has four or five injects (new pieces of information released during the session), each with questions about decisions, communication and evidence.

## Describing your system

[`examples/acme.json`](examples/acme.json) is a fictional company and shows every field.

| Field | What it changes |
| --- | --- |
| `assets` | The injects name your real systems, and the ones that depend on them |
| `data_classes` | The data that is said to be at risk |
| `roles` | Who sits at the table; defaults are used if you list none |
| `controls` | Extra questions, such as what you do if there are no immutable backups |

A scenario is only offered if your model has something it can happen to.

## Running the session

The facilitator page has:

- an exercise clock that follows the system time, so a background tab does not slow it;
- a button that reveals one inject at a time;
- a notes box and a decision box for each inject;
- a **Speaking** list, so you can mark who has the floor as the discussion moves;
- a table for gaps, owners and due dates;
- an after-action summary that fills in as you type, and a Markdown download of the whole review.

The summary reports what was written down: injects revealed, decisions recorded, gaps with no owner or date, planned against actual timing, and the time marked for each participant. Speaking time is only as accurate as your marking, and clock time with nobody marked is shown separately. The page does not score people or judge their answers.

Notes are saved in the browser's local storage so a reload does not lose them. They stay on that computer until you press **Clear saved notes**. Nothing is sent anywhere.

## MITRE ATT&CK references

Add `--attack` to label the injects that describe something an attacker does:

```bash
tabletop generate examples/acme.json --scenario identity --attack -o identity.html
```

The technique names come from MITRE ATT&CK Enterprise v20.1 and are checked against MITRE's published data by [`tools/refresh_attack.py`](tools/refresh_attack.py). Choosing which technique fits which inject was my own judgement. Injects about the response itself, such as a call from a journalist, have no reference.

© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.

## Limits

- I wrote the scenario text as general practice. No incident-response professional has reviewed it.
- It has not yet been used in a real exercise.
- It does not simulate tools or work out attack paths.

[docs/RESEARCH.md](docs/RESEARCH.md) records what I read before building it. To change a scenario, edit `src/tabletop/catalog.json`.

## Still to do

- Review of the scenarios by someone who runs incident response.
- A real session with a team, and changes based on what did not work.

## Development

```bash
python -m unittest discover -s tests
```

There are 47 tests. 22 of them open the generated page in a headless browser through Playwright, with a fake clock for the timing. They are skipped when Playwright or a browser is missing; `TABLETOP_CHROME` points at a browser, and CI sets `TABLETOP_REQUIRE_BROWSER=1` so nothing is skipped there.

## Licence

MIT. Written by Maak ([0xM44k](https://github.com/0xM44k)).
