# Salon Season: how the brief maps onto the engine

This note states what the world does, and why, wherever the
[design brief](../../docs/src/world-designs/salon-season.md) could be read more
than one way. Open engine questions live on their issues: #255 (invocation
context), #792 (packet budget), #801 (Role criteria) and #450 (refusal reasons).

## Favor and readings

- **Faction favor is counted mass in the player's `AssetWallet`.** `Faction` is a
  `CountableAsset` loaded from `factions.yaml`. Like every world asset kind, it
  declares `catalog_id`, which the asset compiler injects.
- **Readouts read factions only.** `AssetWallet.total_value` sums every
  `CountableAsset`, livres included. So readouts go through `favor_mass`, and
  `weighted(mass, row)` is the one weighted sum.
- **A regime change swaps weights and writes nothing.** Each `Reading` in
  `readings.yaml` carries influence and taint rows, plus the episode's Law of
  Suspects rules. The boundary block has no effects. A test checks that the
  wallet is byte-identical across it.
- **Taint is a readout only.** It is displayed at the boundary and has no
  consequence yet.
- **Standing is a `Quality` tier, at two favor per tier.** The cut is a first
  guess.

## Evidence and custody

- **Papers are shape, provisioned by the block that declares them.** Each
  paper lives at `uuid5(block.uid, "paper:<label>")`, so startup, runtime and
  replay all meet the same entity. A Season beat (`PaperBlock`) provisions its
  papers. A case (`CaseBlock`) provisions its packet slots, Victoire's forgery
  and the accused's certificat. All of this happens in `on_story_materialized`.
  Holders get their wallets once per story, in `on_story_ready`.
- **Effects only move custody and presentation.** Taking a paper is wallet
  membership; presenting it is slot membership. Verdicts and counters are node
  state. A paper nobody holds was never written down, so the truth reads
  custody, not existence.
- **The pool is the holder's wallet.** Membership is not exclusive, so the
  landlord and the player hold the same invoice. Presenting co-assigns a piece
  to the packet without taking it from the holder.
- **Holdings are aliased by paper label.** `HasDiscreteAssets` keys holdings by
  `get_label()`, which for a credential token is its definition. A holder could
  not hold both a genuine and a forged invoice without an alias.
- **Subjects are per cast name.** Credential subjects must be packet-local
  looks, so the accused is identified by `uuid5` of their name rather than by
  their `Actor`.

## The committee

- **The committee is a generic Section *comité de surveillance*.** It releases,
  keeps a suspect under surveillance, or refers them to the Revolutionary
  Tribunal: PASS, DENY or ARREST. This does not settle the historical question
  in §7.
- **Each case is the accused's own episode.** It is offered once at the block
  tagged `committee_session`, and the session's scene names the docket as
  Roles. The accused is the episode's owner, read at provisioning. A third case
  costs one actor and one Role line.
- **The session holds the reading and the examiner, and it rules.** Inside a
  case the session is `call.venue`. It is passed to domain methods explicitly,
  for example `case.can_present(label, call.venue)` or `call.venue.rule(case)`.
  Domain methods get no context, so the call is read at each use and never
  stored.
- **The truth is derived, then checked.** `materialize` builds only from values
  and can't take world-held tokens. So the case builds, degrades and derives the
  target first, then calls `materialize` as the consistency check. Charges are
  contraband, so their failure modes are `UNPERMITTED_CONTRABAND` and
  `CONCEALED_CONTRABAND`. `build_valid` refuses criminal contraband, so a truth
  can only reach ARREST through concealment or forgery.
- **Without discretion, an answer moves a case one rung.** A declared charge
  moves between release and surveillance. A concealed charge moves between
  surveillance and referral.
- **Examiner discretion is the kernel's `DISCLOSURE` finding.** When a presented
  paper answers a concealed charge, an examiner who accepts documented excuses
  reads it as declared. That lets one paper move a concealed charge all the way
  to release. Discretion is keyed per packet, which is enough while a case has
  one charge.
- **The proxy is the examiner, and his limits are his data.** Each `Proxy`
  declares:
  - the moves he `refuses` (Lucien: forging);
  - the people he `protects` (the prince: your patron, whom the invoice names);
  - whether he `accepts_documented_excuse` (Lucien does).

  Until Roles can be cast from play-time state (#801), the session finds him by
  the label the suitor choice stores on the player.
- **Forgery is a crime, so a caught forgery costs you.** A commissioned forgery
  is minted looking valid, tagged `forged`. When it is caught, its status
  becomes `FORGED`, it is struck from the packet, and your suspicion rises.
  Pieces you withheld stay withheld.
- **Whether the committee notices is a fact of the pair (session, paper).** The
  catch roll is seeded by both. It gives the same answer however often the
  paper is examined, and from whichever checkpoint the game is replayed.
  Another sitting gets its own reading of the same paper.
- **A forgery is for sale only if your proxy could present it.** It costs 20
  livres to commission.
- **The budget is a local preview, owned by the session.** Each presented piece
  costs two influence, against the reading's influence net of committed
  influence. Ruling commits the cost. Withdrawing before then refunds it. #792
  owns any shared mechanism.
- **A ruled case is closed.** Presenting, withdrawing, forging and ruling all
  refuse a case that has a verdict. Once ruled, the case has no move left, so
  the call returns to the session.

## Authoring notes

- Each piece has its own present and withdraw pair. A withdraw stays hidden
  until something is presented. A `piece_ids` payload can replace the pairs once
  a case has more than about three pieces.
- Action effects run in the successor's namespace. So ruling is a self-loop on
  the case, and the suitor choice stays inside the Season scene, where the
  suitors are in scope.
- Start-block effects don't run at story creation, so the opening livres are
  granted on the first action.
- Proxy refusals are plain conditions until #450 shows their reasons. Where a
  refusal leaves nothing to do, the prose says why.
