# Faie Cities

**Stage:** developed brief; no executable world is claimed.
**Purpose:** prospective management-sim showcase in which the moral record is the inventory.
**Implementation:** in its own repository, `derekmerck/faie-cities` (private for now), with a spike and a
milestone handoff. This brief stays here because it argues with its neighbours. The nearest are
[Patient Zero, #397](https://github.com/derekmerck/storytangl/issues/397) and
[Salon Season, #669](https://github.com/derekmerck/storytangl/issues/669), under the
[showcase portfolio, #395](https://github.com/derekmerck/storytangl/issues/395).
**Lineage:** the `faie_cities` 1.x world pack (sprites; scenes, facilities and phenotypes in YAML)
and the later *Rat Catcher* brainstorm, which reinvented the same story without remembering it.
**Literary sources:** Terry Pratchett, *The Wee Free Men* {cite}`pratchett_wee_2003`, in which
a Feegle in a rabbit skin lets a buzzard pounce on him, then stuns and trains it to ride, and another
plays a helpless baby bird to ambush the cat Ratbag; also his *The
Amazing Maurice* {cite}`pratchett_amazing_2001`, Fritz Leiber's *The Swords of Lankhmar*
{cite}`leiber_swords_1968`, and Robert C. O'Brien's *Mrs. Frisby and the
Rats of NIMH* {cite}`obrien_mrs_1971`.
**Checked:** against `main` at `2c17a725`, 2026-12-26.

## Premise and experiential invariant

You are the Catcher. Settlements pay you to clear infestations of small, clever, winged vermin.
The Spire has fallen, you have about two hundred in cages, and the band is camped at an abbey with
nothing to do until it moves on. They can be trained. They can be hired out, sold, and
harvested. You are good with them.

Some of them turn out to be easier to tell apart than others.

**Recognition is available early and obliges nothing. The more the player understands these
creatures, the more they are worth, and the harder it is to go on counting them.**

The Catcher is a falconer, not a sadist: fond, expert, and entirely instrumental. The register is a
husbandry manual (mews, hobbling, gentling, manning). The horror is in what the prose declines to
notice, so the narration stays as uninterested as he is.

## Pressure and dramatic structure

| Rung | What the player deals in | What it is worth |
| --- | --- | --- |
| Pest | A bounty per head | Little; the village pays |
| Stock | Trainable labour, by the count | A steady income |
| This one | An individual with a name, marks and a history | A specialist's price |
| People | A language, a court, a quarrel | An alliance, or the best merchandise yet |

**The ladder and the holding move differently, and the story lives in the gap.** Knowledge only
accumulates: you cannot unlearn that they are people. Property does not: you can still sell one.

**The knot.** A herald of the Valefaie exiles comes to ask for support for her princess. She does
not consult a reputation score. She walks through the mews and counts. This scene already exists in
the old pack (`unlikely_alliance`), as does its sequel, in which the princess sends her own sister
as a thank-you gift.

**After the knot.** The advanced hive may *approve* of a Catcher who thins its outcasts; the
outcasts may not forgive one who was kind selectively. Both peoples are declining and each blames
the other. The cause is diffuse, with no hidden villain (see *The loop*, below). The empire route is a complete way to play,
not a failure state. The furthest ending is the old pack's body-swap: if a mind can move between
bodies, "faie" was never a kind of person, only a kind of container, and the most efficient body on
the books may not be the one the Catcher started in.

### The loop: the trade makes the infestation

The old pack already contains the cause and never says so. Most faie are sterile, and the sterile ones
nurse the young. When a hive has no nurses, its breeders leave their young in other people's cradles.
The catchers take the sterile ones for labour. So every good season for the trade means fewer nurses,
more changelings, more frightened villages, and more work for the Catcher. Nobody planned it, both
peoples blame the other, and any player can work it out from facts the Catcher recites as husbandry.

Five kinds survive from the pack: garden (earth), corsairs or winders (wind; racers and scouts), tinkers
(fire; craft), gillies (water; toad-like breeders, whose elders rule the Valefaie hive), and a cat-like
dark kind that was named but never written. The first proof needs two at most.

### What names give away

Kinds have homelands, and homelands have names. Nobody explains it. The Catcher writes down antlers beside
an unfamiliar sort of name, again and again, and never connects them. The player does, and realizes that
these animals are *from* somewhere.

- **Her body says who bore her. Her name says who raised her.** Usually they agree.
- **A mixed name is a family.** A surname from one place and a given name from another says that somebody
  married in. Go no deeper: no family trees, and no fractions of anyone.
- **A mismatch may be a changeling.** The gillies leave their young in other people's cradles. Now and then a
  plain village name belongs to someone with wings, because a human family raised her and named her before
  anyone noticed. The Catcher logs it as a clerical error. A player who has learned to read the names knows
  what she is, and that a family may want her back.

This comes from the author's `afreet_city` demographics, where each fictional place had its own mix of kinds
and its own sort of names. Read it forwards only: she is from this place, so she is probably this kind, with
this kind of name. Never work out her home from her name or her body in code. That is the player's job.

It is content for after the first proof.

### The mirror: the Catcher is being gentled

The Valefaie court regards humans much as the Catcher regards faie: large, strong, useful, and
trainable. The alliance questline is ordinary RPG faction progression, with small tasks, prompt
rewards, titles and escalating trust. It is also the princess's husbandry programme.

| The Catcher's journal | The princess's records |
| --- | --- |
| Established diplomatic relations | Specimen approaches the hand |
| Completed a reconnaissance | Follows a two-part instruction |
| Received a medal | Responds to non-material reward |
| Declined payment | Reward no longer required |
| Swore allegiance | Reliable off the leash |

- **The facts agree; the interpretations do not.** Both accounts read the same committed quest
  events. Each side's reading is authored and belongs to that side.
- **She is fond of him, and good at it.** She is the Catcher seen from outside, not a secret villain.
- **The symmetry is not an excuse.** She uses gifts and praise; he uses hobbles. The comparison
  should make his methods look worse, not make everyone equally guilty.
- **It was there from the first scene.** The Catcher boasts of gentling the informer with clove oil and
  promised rewards. The herald does the same to him: a gift, thanks, one small request. Nothing is
  concealed, and the player may notice at any time.
- **He is caught the way a hawk is.** The Feegle's disguise need not be good, because a hungry bird does
  not look twice. The same is true of the rat skins. The Catcher fails to see people because looking
  would cost him money. His appetite blinds him first and trains him afterwards.
- **Kindness is a lure too.** Gold and medals bring the greedy player. "We are few and only you can help"
  brings the kind one. The plea is true, and she has noticed that it works. Being nice is not an exemption.
- **He is a row in her roster**, with the columns he uses for them: aptitude, temperament, post. The
  name column says what the Catcher's says for a creature he never visited.

An efficient quester is her best specimen, as an efficient manager is the ideal Catcher. The full
questline comes after the first proof. The herald's gift, thanks and small request belong in it.

### Uncanniness

The same fabula can be told with rats, homunculi or sprites. Rats make cruelty easy
and recognition hard; sprites reverse that. The evidence available at each rung must be identical in
every skin. Only the vocabulary changes. For research use, assign the skin; do not ask for it.

"The same story" means three things here, and only the first comes free:

| Same | Meaning | How it is secured |
| --- | --- | --- |
| Mechanics | Same facts, choices and consequences | One graph; checkable by test |
| Conclusions available | The same things can be inferred from the words | Must be tested. "Hobbled" may imply different things of a rat and of a girl |
| Experience | Readers notice the same things and care equally | Not secured. This is what the experiment asks |

Camouflage that slips *within* one telling is a different experiment and a good later one. Keep it out of
the skin comparison, where the evidence has to hold still.

## The one new idea: pool and individual

The holding represents the same creatures in two ways: a **count** (forty menials) and a few
**individuals** (three names). Taking one out of the cages promotes her. "You are done with this
one" folds her back.

Folding her back is the darkest move available, and it costs nothing. The total is conserved, her
marks remain true, and nobody who inspects the holding can see them. **Anonymity is how evidence is
buried.** The interface offers it as housekeeping.

Buried, not destroyed. She is still one of the forty, so any later draw may bring her out again, with
her name and his mark on her wing. Being folded back is itself on her record. The Catcher can lose
track of her, but he cannot make it not have happened.

### Why he looks closer

He looks because it pays. The count works at a flat rate; an individual may be worth more, and he can
only find out by taking her out. The best discoveries are about **pairs**: a tinker does twice the work
beside one particular other. He finds kinship as a productivity bonus. Separating the pair then costs him money, which is
the first time his interest and theirs point the same way, and selling one spoils the other.

So individuals differ in ways the ledger can price, and some of the price depends on who else is kept.
This must not become common-to-rare loot, or a set of keys that open new places. The appraisal gets him
to look. What he finds should gradually stop fitting the columns he looked with.

## StoryTangl connection

### Existing rails

| Rail | Use here |
| --- | --- |
| `HasAssets`: counted and discrete wallets behind one holder | The pool and the individuals |
| Transactions with rollback | Promotion and demotion as one two-legged exchange |
| Shape in provisioning, custody in effects (Salon Season's papers) | The next creature exists, unheld, before anyone picks her. "Nobody holds it" already means "it was never written down" |
| Per-cause offers with `call.args` (Balance of Power's crises) | One shared *attend* scene serves every creature; each call carries which one |
| Generated names with receipts (Casting Desk) | The sprite name bank there came from the old Faie pack, with a note to move it when this world lands |
| Concept-linked naming | Anonymous until introduced, per narrator |
| `Origin`: a place as a weighted mix of name banks | Homelands. A surname from one place and a given name from another works today in two steps, each with its own receipt. How likely each place is, and its mix of kinds, are small tables this world owns |
| `Reading`: several weight rows over one record (Salon Season) | The herald, the outcasts and the market each read the same census |
| `history(...)` in conditions | Asking what the player did without keeping a flag that restates it |
| Colony Loop, Incremental Yard | Rollover production and the expedition economy |

### Patient Zero is the mirror, not the template

| | Patient Zero | Faie Cities |
| --- | --- | --- |
| Who changes | The companion regains judgment | The player's knowledge; the creatures were always like this |
| Who objects | She does; she can refuse | Usually nobody in the cage can. A visitor judges |
| Scale | One person, irreplaceable | Many, interchangeable until they are not |
| Optimization | A dominant feed-and-train loop would be a design failure | The dominant loop is the subject. The accounts converge; the lives behind them should not, and the question is who can tell |

They should share evaluation, not machinery. #397 asks for two walks that end in the same mechanical
state with different histories; demotion produces that pair in four choices. #397 also asks that
players never be ambushed: evidence and alternatives come before the act. That binds the rat skin
hardest, and is why the evidence must not vary by skin.

[Salon Season](salon-season.md) rereads one record under a new regime, and its evidence survives
because someone holds it. Faie supplies the inverse: someone lets go.
[Cruelty Experiment](cruelty-experiment.md) is the model for one world under several profiles, which
is what the skins are.

The three make one argument. Patient Zero: what was done to a person still matters as she changes.
Salon Season: the same record means something else to a new regime. Faie Cities: what was done still
matters when the books insist nobody in particular was there.

(wd-faie-chop-shop)=
### Automata Chop-Shop is the workbench sibling

The {ref}`Automata Chop-Shop <wd-automata-chop-shop>`
([#333](https://github.com/derekmerck/storytangl/issues/333)) was roughly the third iteration of this idea, with less
dubious ethics. Treat each world as a lab for the other, so that shared features are generalized from evidence.

**The overlap is the pattern, not the details.** Both are stories told in the gaps of a running business:

| Part of the pattern | Here | Chop-Shop |
| --- | --- | --- |
| **Stories arrive.** Somebody turns up, at random or because an affordance was planned for them | The herald, the princess's sister, a family who may want someone back | Recurring customers, inspectors and rivals. The seed asks for recurring people and pressures |
| **Resources are assigned and kept up.** Who does which task, in which facility, at what cost: a spreadsheet | The workshop, the corsairs, the rent | Machines, parts and permits; repair, work and upkeep |
| **A cadence of maintenance.** The day or week turns, and routine events come due | The weekly reckoning, the market, inspections; later raids and standing orders | Inspections, tending the shop, upgrades, races and training, setting policies |

The three feed each other. The cadence gives a story somewhere to arrive, the story changes what the resources mean,
and upkeep is why the player cannot simply wait. The Chop-Shop's written seed so far covers one machine and its
mechanics, and does not yet specify a calendar.

**One detail also lines up.** The Chop-Shop's open question is how one description of the machine can serve both
vetting and what it can do. The hobble is a one-mark case: the corsairs' entry rule, the risk that she bolts and the
herald's census all read it, and none keeps a copy.

**Where they part.** An automaton is assembled from parts, and a bad configuration can be remediated. Nobody here
has parts, and a hobble is permanent. The inspections share a slot in the cadence but not a question: one asks
whether a thing is permitted, the other what was done. They should not be merged because they look alike.

**Suggested rule, not yet decided:** keep a feature in the world that needs it until the other world needs it too,
then generalize from the two working cases.

### What a spike established

A throwaway world, now in that repository, ran in EAGER and LAZY, with JSON restore:

- Promotion mid-run mints distinct individuals, each named and separately marked. The total is conserved.
- A failed second leg restores the count.
- Rolling back and replaying yields the same creature at the same address with the same name.
- A folded creature can be drawn again, with her name, her mark and a record of having been folded. Forty
  creatures are never more than forty identities. (The first version got this wrong: she never came back,
  and a forty-first was written down in her place.)
- Three walks (untouched; hobbled and kept; hobbled and folded back) are one class to the economy.
  The herald's count groups the first with the third. The graph separates the first from the other two.

So **no engine change is needed for promotion**. The earlier worry, that each creature must own a
lazily built episode, dissolves once one shared scene is called *about* her. Three things to know
before building:

1. **Offers are planned before custody moves.** An offer built from current custody appears one visit
   late. Build it with the unheld creature and gate it on custody.
2. **Pass the creature's native `UUID` in the call payload**, never `str(uid)`, as the
   [coding style](../contrib/coding_style.md) requires. `Action.payload` is untyped, so nothing
   catches the mistake until the saved story refuses to load.
3. **Cost grows with individuals held.** A step went from roughly 0.01–0.02 s with none to 0.15–0.2 s
   with thirty, each holding one offer, unprofiled. Individuals should be few, which the fiction
   wants anyway.

### Bot parity

Parity is opt-in per world; this one opts in to demonstrate it. The same functions feed the prose and the info channels, so a program can play without reading the
story. What the Catcher can currently know is computed once: `roster` (key, name, skills, post) and
`facilities` (skill used, places filled). The round report, the assignment screen and two channels
all render those. A second spike test plays the same week both ways through the Service:

| | Info calls | Clicks | Creatures it learned the name of |
| --- | --- | --- | --- |
| Reader, using each creature's scene | 0 | 4 | 2 |
| Bot, using the roster and one bundled order | 2 | 1 | 0 |

Both reach the same assignment. The bundled order is atomic: an overfull facility or an unknown
creature refuses all of it. Creatures are addressed by a world-owned key, so no graph id is needed.

**The bot is the ideal Catcher.** It runs the mews perfectly and never meets anyone. That makes it a
test instrument as well as a feature. Two are enough to start, compared at equal cash and headcount:

- **Greedy:** takes the best return on offer. Shows whether selfish play ever needs an individual.
- **Curious:** attends everyone, regardless of return. Shows what there was to find.

Report how many individuals each met and kept, how many facts each uncovered, and what the herald would
make of each holding. These describe a playthrough; the player never sees them as scores. A bot that
plans several weeks ahead needs a real planner and can wait.

**Later: standing orders.** After KoLmafia, whose command line, desktop and browser interfaces drive one
engine. A standing order is data the player owns ("best craft to the workshop; hobble anything that
flees twice"), written over the roster's published columns and applied at rollover. The backend and any
client can evaluate the same rule on the same rows, so a client can preview it, and a bot can write the
rules instead of the assignments. It must be a closed vocabulary, not expression strings from a client.
It also belongs to the story: once a policy does the hobbling, nobody decided to. The ledger should say
which order did it. Outside the first proof.

### Figures

The SVG forge descends from art made for this game, so paperdolls are a natural fit. They come after the
text proof, and the text must always stand alone.

- **The count is a crowd.** The cages are one picture of everybody: flat figures in rows, all different,
  and too many to look at. It follows the author's own *2 are the same* sheet, which owes something to
  Warhol and to *Where's Waldo?*
- **Taking someone out gives her a figure of her own.** Folding her back returns her to the crowd, wings
  still lowered. The herald glances over it and sees stock. A player who goes looking can find her. Drawing
  her again brings back the same figure.
- **The text offers the same search.** "Look along the cages" must be able to find her too.
- **Later, a painted plate.** An individual may also get a generated illustration made from her flat
  figure, like a plate in the husbandry manual, with one invented face that stays hers. The flat figure is
  the record: a plate that loses the lowered wings is discarded. Generated plates are an open step in
  [#661](https://github.com/derekmerck/storytangl/issues/661).
- **The mark is on the wing.** A hobbled creature is drawn with her wings lowered: the same recipe with
  one part swapped. The prose must say so too. A figure may never show evidence the text leaves out.
- **Kinds are recipes.** Wings, body and palette tell the kinds apart. The old art covers most of them:

| Kind | Old art | Note |
| --- | --- | --- |
| Corsair or winder | Dragonfly wings, raised and lowered | The only pair needed for the first figure |
| Tinker | Bug wings, goggles, work gloves | |
| Garden | Butterfly wings; fairy and sprite sets as alternatives | Sprite wings also have a lowered version |
| Gilly | Toad head, hands and feet; skeletal wings | The old art files describe this body as "troll, buffo" |
| Dark | Cat head, tail and claws | |
| The Catcher | Coat, apron, and a hood with a beak | He dresses as a plague doctor |

A second probe drew all of these through the repository's own catalog, recipe and forge, with **no engine
change**. The work is in the world: choosing a small extract, and mapping the art's layer names to colour
channels. Neither old master is in the repository, and they do not share a coordinate frame, so one figure
cannot mix parts from both. Only the older one has lowered wings and the Catcher's clothes; the newer one
has better shading and the toad. The author made all of it, so the suggested route is the newer
master plus one new lowered dragonfly pair.

The crowd should be a single flattened image, remade only when the holding changes. Nobody has measured
its cost yet. Its members need no stored recipes: a seed and a number are enough to draw a stranger, and
taking her out is what writes her recipe down. The author's *CryptoFaie* collectibles (2021) worked this
way, and warned buyers not to become too attached.

Figures are adults in ordinary working clothes. The old art's restraints and lingerie are not imported.
The hobble is a pair of lowered wings and a line of prose, and needs nothing more.

### Missing or undecided

| Need | State |
| --- | --- |
| Facility screens: assign many creatures, then end the week | **The main open question.** [#808](https://github.com/derekmerck/storytangl/issues/808) holds further menu-navigation-as-steps in favour of one bundled move, and proposes a control-panel witness. The mews is another consumer. The spike submits a bundle as an undeclared payload; the typed form is what is missing |
| Pacing between story beats, dated events and random inspections | Cedar City does this in its own code with no engine change ([#703](https://github.com/derekmerck/storytangl/issues/703)). Follow it. A rule for how often random filler fires is still missing |
| The herald's reading over *condition* | Salon's weighted sum is world-local and reads faction counts. Reading marks on held individuals is a second consumer and should stay local for now |
| Comparing two walks under a named observer | Research under [#692](https://github.com/derekmerck/storytangl/issues/692) and [#766](https://github.com/derekmerck/storytangl/issues/766). The skin claim needs it; the first proof does not |
| Siblings (the princess's sister) | Find-and-update provisioning copies the source. Kinship should be asserted separately, so that copying never implies family |
| Vantage and observation | Still design only. Not needed for the first proof. The princess's records can start as a second authored wording of the same quest events |
| Paperdoll art | Recipes, palettes and winged or toad figures work today (see *Figures*). The newer master needs a lowered pair of wings drawn for it. Broader coverage is tracked in [#661](https://github.com/derekmerck/storytangl/issues/661) |

World-owned throughout: husbandry vocabulary, condition channels, prices, the census, each faction's
weights, and all prose. State-change cues ("obedience rose") are derived from the effect and a
per-world channel table. Authors do not mark them up, and clients never learn what obedience means.

## First playable proof

Text first, on the CLI, about ten minutes:

1. The Spire falls. Two hundred are counted, and one informer is kept out: the first individual.
2. Two rollovers with two facilities and a market. The bounty and the rent make use the easy path.
3. At least one creature is promoted, named and marked. Alternatives are visible and priced. One pair
   works better together than apart.
4. One creature can be folded back into the count.
5. The herald walks the mews. The knot computes a census once, as plain facts (`held`, `hobbled`,
   `sold`), registers it by name, and two readers weigh it differently. What she counts, and what she
   lets pass, shows what her princess wants. She is an envoy, not the author's conscience.
6. Her offer differs in what she asks for and what she will not say, across at least two walks with
   the same cash and headcount.

**This would be falsified if:**

- the herald's scene needs a morality counter written by earlier scenes;
- playtesters who fold a marked creature back do not notice that they have hidden something;
- a competent player never promotes anyone, because the pool alone is always enough (a greedy bot can
  check this before any playtester does);
- players finish wanting a more efficient mews. Sinclair wrote *The Jungle* for the workers, and readers
  worried about the meat;
- changing the skin changes which choices are available;
- different players' creatures end up with the same histories, not just the same accounts.

## Unresolved questions

- Is the pair bonus enough to make a selfish player look closer? The rule is not in the spike, and the
  greedy bot is the first test of it.
- Does the herald ever learn about the folded? Someone who was in the next cage might. That would be
  the first real use for a creature as witness. (The Catcher himself can already meet her again.)
- Does the player ever read the princess's records, and how? Finding them is a twist; being shown them,
  proudly, by someone who thinks he will be pleased is worse and better.
- Was the informer bait? She was caught in a rat-run and led the Catcher to a hive the court may have
  wanted gone. It fits, but it must stay one faction's opportunism, not the hidden plot behind everything.
- How much may the round report do? It is the most-read prose in the game and effectively a character.

## Considered and rejected

- **A humanity or cruelty meter.** It decides what an act meant when it is written. Facts are
  registered at the knot and each reader interprets them.
- **An owned episode per creature.** Unnecessary; one shared scene, called about her.
- **Stopping histories from looking alike in the accounts.** Right for Patient Zero, wrong here: that is
  the subject. Histories that *are* alike, because every competent player does the same things to the
  same creatures, would still be a flaw.
- **A hidden true villain.** It would absolve everyone else.
- **Letting the player choose the skin at the start.** It announces the subject and spoils the comparison.
- **Lingering on bodies.** Breeding and egg harvest are ledger lines. The prose has no appetite.
- **The whole three-act arc, the body-swap, or the old pack's minigames in the first proof.**
