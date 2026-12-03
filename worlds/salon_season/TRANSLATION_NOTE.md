# Salon Season: Appendix A against main (2026-12-03)

Recheck of the design doc's
[Appendix A](../../docs/src/world-designs/salon-season.md#appendix-a-engine-resolutions)
against `main` at `d2d0e4a`, written while building the first slice (#669).
Status words: **holds** (built as written), **adjusted** (built, but the brief's
wording doesn't match the API), **contradicts** (the brief asks for something
the kernel does the opposite of), **gap** (worked around world-locally; a
promotion or engine question).

## A.1 Favor and readouts

| Brief | Main | Status |
| --- | --- | --- |
| Faction favor as `CountableAsset` in the player's `AssetWallet` | Singleton keys landed (#656). `Faction(CountableAsset)` loads from a world catalog (`factions.yaml`); it needs a `catalog_id` field because the asset compiler injects one | holds |
| Readouts read faction assets only | `AssetWallet.total_value` sums every `CountableAsset` at its `value`, livres included. That confirms the A.1 hazard | holds (world filters) |
| A weighted-sum method on the wallet, `total_value` re-expressed through it | Not on main. The world has `weighted(favor_mass(wallet), row)`: two lines, which is the promotion candidate | gap, as planned |
| Regime change swaps readouts and writes nothing | `Reading` singletons (`readings.yaml`) carry influence/taint rows and the episode's Law of Suspects rules. The boundary block has no effects; a test checks the wallet is byte-identical across it | holds |
| `standing(f) = Quality(w[f] · favor)` | `Quality` is a 1–5 `IntEnum`. The tier cut (two favor per tier) is a guess | holds, tuning open |

## A.2 Assembly-mode credentials

**Truth is the offer: holds, with one wrinkle.** `ScenarioOffer` still defaults
to PASS and `materialize` still raises on disagreement. But `materialize` only
builds from `(region, purpose, contraband, failure_modes)` through
`build_valid` + `degrade`. It is a value-shaped truth builder and cannot take
world-held tokens. So the truth and the presented packet really are two objects,
which matches A.2's intent. To derive the target first, the world builds, degrades
and derives once, then calls `materialize` as the consistency check. The pure
`_offer_disposition` preflight would do this in one call, but it's private.

- Charges are contraband, so their failure modes are `UNPERMITTED_CONTRABAND` /
  `CONCEALED_CONTRABAND`. `MISSING_PERMIT` targets the *purpose*. I got this
  wrong first; the test caught it.
- `build_valid` refuses CRIMINAL or FORBIDDEN contraband. So a per-se crime
  cannot be an offer's truth. ARREST truths come from concealment or forgery.

**One answer moves a case one rung: contradicts Appendix C's assembly line.**
Under `derive_defects`:

| Charge | Answered | Unanswered |
| --- | --- | --- |
| declared | PASS (release) | DENY (surveillance) |
| concealed | DENY (surveillance) | ARREST (referral) |

"Presenting the exculpatory piece yields release and sandbagging it yields
referral" can't hold for one piece. The slice witnesses both halves instead:
Madeleine's invoice (release vs surveillance) and Hélène's letter (surveillance vs
referral). I think the lattice is right for this world. Under the Law of Suspects,
having hidden something is itself suspect, so Hélène lives under watch even when
cleared. **Recommend amending Appendix C** to "each answer moves its case one
rung". The alternative is to let a presented piece also supply the kernel's
`DISCLOSURE` finding (`finding_status`), so the letter both answers the charge and
proves it was declared. That would reach release in one move. It's a plausible
reading of the seam, but untested, and I didn't build it.

**FORGED status: contradicts "an uncaught forgery wins".** `derive_disposition`
treats any `FORGED` component as a crime, so a forgery minted with that status
arrests whoever it was meant to save. The slice separates what the record shows
from who made it. A commissioned forgery is minted looking valid, tagged
`forged`, with `provenance:victoire`. The catch roll is a seeded
`Random(f"{case.uid}:{piece.uid}")` against `catch_chance`. A caught piece gets
status `FORGED` (now known), is struck from the packet and listed on the case, and
raises suspicion. Tags as provenance are rough. Thermidor needs "who forged it" as
real data.

**The player's pool: adjusted.** A.2 puts the pool in the packet's `unpresented`
slot. On main, discrete holdings are graph-owned and membership isn't exclusive
(#653, #662). So the pool *is* the player's discrete wallet, and presenting
co-assigns a piece to the packet slot without leaving the holder. The landlord
holds the same invoice token as the player. Copying into `unpresented` would be a
second pool. **Recommend amending A.2.**

**Per-case budget via `tracked_resource`: gap.** `SlottedContainer` budgets don't
fit as written:
- `tracked_resources` is a ClassVar, and `CredentialPacketManager` has none.
- Capacity is read once, from `owner.max_<resource>`, at model validation, which
  runs before `bind_owner`.
- `recalculate` sums every slot, `unpresented` and id included.
- Cost needs `get_cost` on the component. `CredentialDefinition` is frozen with
  `extra="forbid"`.

The world keeps a preview instead: `PIECE_COST × presented` against
`influence − committed`, checked in `can_present`. That belongs to #652's assembly
convergence, not here.

**Committed influence: holds.** It's a `Ledger` countable in the wallet. Commit
debits the preview cost. Withdrawing before commit refunds within the case,
because the preview is recomputed from what's presented. A test checks that case
two's capacity shrinks.

**Challenge: not built.** It's in Appendix C, but the slice has no prosecution
pieces to strike yet: charges are possessions, not components. Challenge needs
the prosecution's witnesses to hold their pieces, which is the Thermidor
custody question (§5, point 1).

## A.3 No generic offer

Untouched and still right. The slice hand-wires two salons, with no invitation
letters (out of scope per #669).

## #551 move contract

Closed. The slice uses plain self-loop choices with effects (`case.present(...)`).
At two cases this is fine, if noisy: every piece needs its own present and
withdraw pair in YAML. Once a case has more than about three pieces, I'd move to
one action with a `piece_ids` payload.

## Other friction met on the way

- **Holding two copies of one document.** `HasDiscreteAssets` keys holdings by
  `get_label()`, which for credential tokens is the definition (`token_from`).
  Without an alias, a holder can't hold a genuine invoice and a forged one. The
  world aliases by token label. Worth a look in #652.
- **Subject identity.** Credential subjects must be packet-local
  `HasSimpleLook` nodes, so an `Actor` can't be the accused. The world uses a
  `uuid5` per cast name, which `bind_owner` turns into a look. Fine for the
  slice, but wrong once dossiers are about people the player met.
- **Action effects run in the successor's namespace.** A "commit, then go to a
  ruling block" action can't see `case`. The verdict stays on the case block
  (commit is a self-loop), which reads fine.
- **Start-block `effects` don't run at story creation.** The opening livres are
  granted on the first action. This may be intended.
- **Refusals don't show.** Proxy convictions are plain `conditions`:
  - Lucien won't commission a forgery;
  - the prince won't present an invoice that names his cousin.

  The reason doesn't reach disclosure yet (§5, point 3).

## Open question settled for the slice

**Which committee:** a generic Section *comité de surveillance*. It releases,
keeps a suspect under surveillance, or refers them to the Revolutionary Tribunal.
That maps onto PASS/DENY/ARREST without settling the historical question in §7.
