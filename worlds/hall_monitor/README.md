# Hall Monitor

`hall_monitor` is the school conformance world for the reusable credentials
mechanic. It exposes a world-local `school` catalog, fixes that catalog on its
Hall Monitor scenario type, and lets the script configure one sampled morning
shift with a deterministic seed, disposition distribution, and recurring
student encounter.

The world keeps school vocabulary—student IDs, teacher signatures, doctor's
notes, and office referrals—in its catalog and presentation profile. The shared
credentials game still owns packet materialization, availability, inspection,
mediation, disposition resolution, scoring, and persistence.

Hall Monitor also demonstrates world-authored consequence return. Its recurring
Mira Quill medical-note case records a durable, bearer-attributed inhaler outcome
after UPDATE, but reveals it only from the later attendance-note beat using the
bearer's then-current graph presentation. The credentials mechanic supplies the
case receipt; it does not decide the school meaning or change scoring.

The attendance note also prepares one authored return encounter. That encounter
uses a fresh packet with the same graph-owned bearer UUID and receives the first
case receipt as semantic prior context. Its recognition prose resolves the
bearer's current presence only when the return is entered.

## Playable-vertical acceptance

The playable invariant is that a player can understand a school-paperwork
decision without being told the evaluator's answer: inspect Mira Quill's note,
make a ruling from its visible missing signature, and later understand the
world-authored inhaler consequence and return encounter.

The worked vertical has parity at these surfaces:

- **Mechanical:** the credentials loop scores the ruling; the Hall Monitor
  authority records only an attributable receipt-derived consequence.
- **Narrative:** the attendance note exposes the later school-specific outcome,
  and the return resolves the current presentation of the same bearer.
- **Text/media floor:** packet and document prose remains sufficient when no
  generated card is available; media is additive rather than a prerequisite for
  deciding.
- **Visual witness:** the second fixed encounter presents Rowan Vale with red
  hair while the generated student-ID card depicts its distinct blond recorded
  subject. The ordinary subject-binding defect remains undisclosed until the
  player inspects or verifies the ID.
- **Playable client:** the reference web client renders packet pieces,
  inspection findings, and public action labels without receiving an expected
  disposition or hidden validity field.

### Three walks, two observations

The [Service comparison test](../../engine/tests/loaders/test_hall_monitor_world.py)
reads the desk's committed case receipt and the later attendance note for the
same bearer. It exercises these three walks for [#766](https://github.com/derekmerck/storytangl/issues/766).

| Walk | Desk expectation → ruling | Attendance note |
| --- | --- | --- |
| Refuse as presented | DENY → DENY | Inhaler stays at the desk |
| Grant as presented | DENY → PASS | Mira reaches the nurse with her inhaler |
| Reissue the retained waiver, request ID, then grant | PASS → PASS | Mira reaches the nurse with her inhaler |

Comparing correctness groups **refusal and the prepared grant**. Comparing reported
arrival with the inhaler groups **both grants**. The complete expectation/ruling
pair distinguishes all three. Reissuing the waiver makes the ID request available
while the evaluator still expects DENY. Supplying the ID changes that expectation
to PASS.

These results establish crossing groupings for the selected observations on
these walks ([#692](https://github.com/derekmerck/storytangl/issues/692)). The
attendance note is evidence of arrival with the inhaler. Treatment, symptom
relief, and the student's later options are outside that observation.

The [witness sidecar](supplication_witness.yaml) binds the desk, petitioner,
request, earlier case, waiver, and attendance note. The check also follows the
same waiver ID through the custody receipts into the packet used for the ruling.
Three controls alter one premise at a time in the captured evidence:

| Control | Why the match fails |
| --- | --- |
| Bind Tess instead of Mira | The recorded desk encounter does not match the bound petitioner. |
| Give both unprepared walks a waiver on arrival | Earlier preparation no longer explains access to the waiver. |
| Keep the favorable note but withhold the ID and leave the evaluator at DENY | The note still reports arrival, while the desk lacks evidence for a prepared PASS. |

The controls are evidence variations applied to the same check. The three
positive rows come from actual Service walks.

### Repeatable local pass

Start the service and client in separate terminals. The client is a rendering
witness; create the local session through the documented REST API first.

```bash
poetry run tangl-serve
curl -X POST 'http://127.0.0.1:8000/api/v2/user/create?secret=dev-secret-123'
curl -X POST \
  'http://127.0.0.1:8000/api/v2/story/create?world_id=hall_monitor&init_mode=EAGER' \
  -H "X-API-Key: $(curl -s 'http://127.0.0.1:8000/api/v2/system/secret?secret=dev-secret-123' | jq -r .api_key)"
cd apps/web
VITE_DEFAULT_API_URL=http://127.0.0.1:8000/api/v2 \
VITE_DEFAULT_WORLD=hall_monitor \
VITE_DEFAULT_USER_SECRET=dev-secret-123 \
yarn dev
```

In the browser, first meet Tess Alder and inspect her incomplete medical waiver.
You may retain that visible document at the desk or settle her case normally.
Later, Mira Quill has no medical waiver: without the retained document, the
ordinary deny/compassionate branches remain available and no reissue action
appears. With the retained document, the authorized reissue completes the same
component and issues it into Mira's fresh packet; the ordinary credential
evaluator then derives `PASS`. A rules-correct `Send back to class` path still
reveals the inhaler outcome at the attendance note and offers `Meet the
returning student`. An incorrect compassionate `Allow onward` path produces the
contrasting world-authored outcome without changing the underlying score rule.
An arrest does not offer a return. The return is an ordinary new credential
encounter: its packet is fresh, while its bearer is the same live graph subject.

### Current framework friction

- The web client consumes an existing session rather than owning session/world
  selection; REST creation is available at `/story/create`.
- The web client gates API-backed components until authentication completes and
  disables prior transcript choices, so the current live frontier remains the
  only submit surface.
- Service world resolution reuses one compiled world per configured directory
  set. This prevents repeated service reads from recompiling the same singleton
  world during media and journal delivery.

## Art

<p align="center">
  <img src="../../.github/assets/hall-monitor-desk.png" alt="The monitor's station" width="620">
</p>

The monitor's station. The packet panel on the right is the same `zone` and `piece` fragments the CLI prints as numbered rows -- the student's ID and a doctor's note, with the typed inspect choice below.

`media/` ships a small brutalist civic pack of block backgrounds, conformed to the
client's 320x200 logical surface. Two plates cover the world: the hall, and the monitor's desk.

The world plays identically without them — every plate is `media_role:
narrative_im`, which any client may ignore, and the CLI never asks for one. Art
is additive here in the same sense as in `repartee_loop`.

`media/manifest.json` records what ships; `media/provenance/jobs.json` records
the workflow, models, parameters, prompts, seeds and reference-image hashes that
produced it, with the worker endpoint redacted. `media/AGENTS.md` adjudicates why
these files are committed binaries.
