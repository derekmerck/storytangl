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

**Severity tiers and examiner discretion: holds, once read Derek's way
(Dec 4).** The kernel already encodes the contraband ladder:

| Tier | Kernel | Committee reading |
| --- | --- | --- |
| Criminal to possess | `RestrictionLevel.CRIMINAL` | Referral, whatever you present |
| Mid-level, declared and yielded | `FORBIDDEN` with `DISCLOSURE: declared` and `RELINQUISH: yielded` | Amnesty (not used in the slice yet) |
| Concealed | `concealed=True`, no answer | A crime in itself: referral |
| Concealed, then "I forgot" or "I did declare it" | the `DISCLOSURE` finding | **Examiner's discretion** |
| Any forgery | `CredentialStatus.FORGED` | A crime: intent to deceive |
| Wrong seal or signature | `MISSING_SEAL` / `BAD_DATE` vs `FORGED` | Ambiguous intent: the examiner decides |

Without discretion, an answer moves a case one rung:
- a declared charge goes release ↔ surveillance;
- a concealed charge goes surveillance ↔ referral.

Discretion is the axis that lets one piece swing a concealed charge all the
way from referral to release. In committee, the **examiner is the proxy**.
`CaseBlock.findings()` passes `DISCLOSURE: declared` to `derive_disposition`
when a presented piece answers a concealed charge and the proxy accepts
documented excuses. Lucien does (due process); the prince has no pull in a
Section committee *(guess)*. So Hélène's letter frees her under Lucien and only
gets her surveillance under the prince. That is the brief's "the proxy is a
relationship, not a vote" falling out of a kernel seam that already exists.
Appendix C's assembly line holds as written for a fixed case and proxy.

Discretion is keyed per packet, not per charge (`DISCLOSURE` is one key).
That's fine with one charge per case; a case with two concealed charges would
need it per indication.

**Forgery: holds, with "caught" read as the examiner's call.** Any forgery is
criminal, and `derive_disposition` agrees: a component the committee sees as
`FORGED` reads as a crime. "An uncaught forgery wins" is about what the
examiner *sees*. A commissioned forgery is minted looking valid, tagged
`forged`, with `provenance:victoire`. A seeded catch roll
(`Random(f"{case.uid}:{piece.uid}")` against `catch_chance`) stands in for the
examiner noticing. A caught piece gets status `FORGED`, is struck, and raises
*your* suspicion, since the intent to deceive was yours.

The roll is a **stable fact of the pair (this committee, this paper), not a fresh
draw**. The same forgery before the same committee is noticed or not however
often it is examined, and from whichever checkpoint it is replayed. A second
committee (Spring 1794, Thermidor) is a new case, so it gets its own reading of
the same paper. Replay evidence:
`test_forgery_roll_replays_from_before_the_forgery_exists`.

**Next step (design, not built): the wrong signer.** Derek's example: a petition
signed by the stable boy instead of the king. The stable boy may be a
legitimate signer for some documents, but not for a writ against the treasury.
So a wrong signature isn't a forged seal. It is a *real* signature by someone
outside their authority for this kind of document. Four backstories produce
the same page, and the page can't tell them apart:

| Backstory | Who erred | Reads as |
| --- | --- | --- |
| The supplicant knew the stable boy couldn't sign it | supplicant | intent to deceive: forgery |
| The stable boy claimed an authority he didn't have | stable boy | the supplicant is a victim |
| The treasurer refused, and this was the fallback | supplicant, openly | a missing permit: mitigatable |
| The treasurer had the stable boy sign, to refuse without refusing | the institution | evasion, and its own evidence |

Proposed shape, in today's vocabulary:

- **Authority is scoped data on the signer.** `CredentialDefinition` already
  carries `issuer_group`. A signer is a holder (an `Actor`) whose authority
  lists the document kinds or indications they may attest. A wrong-signer piece
  is a valid-looking component whose signer is out of scope. That is a new
  defect for the examiner to read; it is neither `FORGED` nor `MISSING_SEAL`.
- **The backstory is truth, not record.** It lives on the world side, like the
  `ScenarioOffer`. The presented packet shows only the signature. The examiner's
  discretion picks a reading: slip, deception, or refusal. The proxy and the
  episode's reading weight that choice, which replaces the flat catch roll.
- **The backstory is itself evidence with holders.** The stable boy, the
  treasurer and the supplicant each know a version. Calling one as a witness is
  a custody question (§5, point 1), so a wrong signature can become a case of
  its own at Thermidor.
- **For Salon Season,** Victoire's cheap forgery and the patron's identity papers
  are the natural first consumers. The patron "genuinely saved you through an
  illegitimate identity arrangement". Who signed your papers, and did they have
  the authority? That is the protagonist's own wrong-signer question.

Tags as provenance are still rough: Thermidor needs "who forged it" as real
data.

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
`influence − committed`, checked in `can_present`. It stays local until #652's
owner-bound capacity and cost witness settles the shared mechanism. This is not
a second budget subsystem.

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

- **Effects set state; provisioning makes shape (Derek, Dec 4).** Shape is
  built in the standard lifecycle (#780):
  - `on_story_materialized` provisions each Season beat's papers and each
    case's packet slots, forgery and certificat, at startup and for any node
    realized later;
  - `on_story_ready` gives each holder its wallet, because holders are
    providers, not traversable nodes.

  Authored effects only move custody (wallet membership) and presentation (slot
  membership), and record verdicts and counters. Replay from any checkpoint
  therefore meets the same entities. A paper nobody holds was never written
  down, so truth reads custody, not existence. This doesn't make the world
  LAZY-compatible by itself: LAZY is untested, and the holders' setup assumes
  they exist at startup.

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

  The reason doesn't reach disclosure yet (§5, point 3). That is #450's job
  (refusal reasons on the failing predicate); the world will adopt it there.

- **Engine features: adopt when needed, not as prerequisites.**
  - #781 (history Selector) is the right tool once a case needs *when* or
    *where* something was said. Current-node properties are not historical
    snapshots, so remarks should move to it then.
  - #782 (invocation context) matters once cases become character-owned
    episodes that need the session's proxy. Neither blocks this draft.

## Open question settled for the slice

**Which committee:** a generic Section *comité de surveillance*. It releases,
keeps a suspect under surveillance, or refers them to the Revolutionary Tribunal.
That maps onto PASS/DENY/ARREST without settling the historical question in §7.
