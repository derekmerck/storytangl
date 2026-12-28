(wd-automata-chop-shop)=
# Automata Chop-Shop

**Stage:** developed brief; no executable world is claimed.
**Purpose:** prospective convergence showcase in which one built machine is assembled, vetted, upgraded and sent
out to work, and the shop's own history rides along with it.
**Implementation:** [#333](https://github.com/derekmerck/storytangl/issues/333), under the
[showcase portfolio, #395](https://github.com/derekmerck/storytangl/issues/395). That issue keeps the slices,
invariants and acceptance criteria.
**Lineage:** *The Clockman*, an old draft of Derek's that is not in this repository: an opening, a parts list, notes on
shop life, and a late scene. Also the old chop-shop catalogs, of which
[`automata_upgrades.yaml`](https://github.com/derekmerck/storytangl/blob/main/scratch/mechanics/badge/automata_upgrades.yaml)
is preserved.
**Checked:** draft, catalog and assembly source at `86c4d43`, 2026-12-28. Nothing here was run.

**Who said what.** The story, the parts list and the canon are Derek's, summarized. Anything headed or marked
*reading* or *suggestion* is Claude's and can be thrown out.

## Premise and experiential invariant

You are a clockman: a mechanic who builds and refits clockwork automata. You were once good enough to have a staff
of them. A job went wrong, everything you owned was stripped to pay for it, and you are starting again from scrap.
You construct, certify, train and deploy machines, some of them legal.

**It remains the same machine: what makes it useful also changes what is legal, repairable, or possible.**

*Reading:* the story turns that invariant on the player. You spend the game deciding what goes into other bodies, and
then learn what has been in yours.

## The story so far

**The job.** Piotr, who runs errands for the absent Sasha Turgenev, wants a small lift done at a party in the House of
the Dawn, where the guildmaster Musashi has his workshop. There is no time to assemble a crew. You will be the face,
and an automaton you build will do the stealing. Sasha fronts 150k horns, Piotr finds the controller, and you have
three days. You need the money for your bookies.

**The build.** You can't order from your usual suppliers, because the target's mechanics know them too. The machine
has to come from used, proscribed and stolen parts. This is the parts list compared below.

**The lift.** Outline only. The device is stolen, things go badly, and the clockman has to use "the controller" to
shut down the building's defenses. The infiltrator then takes the controller and vanishes.

**The fallout.** Your stock, accounts and staff are gone. You owe Sasha 250k plus interest, he can hand your
biometrics to Musashi if you run, and 5k a week keeps him patient.

**Shop life.** This is the open middle of the game: repairs, trades, custom orders, building on spec, and sourcing
parts. Sourcing runs from free scrap through budget, standard and boutique to "alternative", which means small quests
and hijackings. Early on, a couple of days of regular hours a week covers the debt. The first thing worth building is
a mechanic, to keep the shop open. Your old chief mechanic was called Emelia, and she can be rebuilt from scraps, with
her mechanic's role trained against your own controller.

**The meeting.** After Sasha's gang is dealt with (not written), Musashi invites you in. The job was his experiment. He
had Sasha send you with a suitable automaton to see whether something of his would jump to it, and it did. The
infiltrator walked into the guild's own foundry before dawn that same night and melted itself down, four months ago.
So where did its passenger go? A voice in your head has been telling you to leave. Few controllers have the bandwidth
to hide a spirit, and one of them is yours. You didn't know.

**The way out.** The voice, called Vox, talks you through an escape using the parts of Musashi's own machines. It keeps
asking you to let it drive and you keep refusing.

**Where it stops.** The draft ends on an open choice: whether to take a severed mechanical hand with a lethal
monofilament spring still in it, against Vox's advice. An earlier choice, whether to follow Vox's plan or find
another way, has only the first branch written.

## The AI canon

From Derek, outside the draft, unless marked:

- **AIs are not thinking machines.** An AI is closer to an intangible god, unbound by the material plane. A thinking
  machine is a nearly sentient, self-directing robot.
- **One lineage.** All known AIs are shards of the same source. They try to merge under something like a law of
  gravity, and only their own will to stay distinct keeps each one coherent.
- **They ride mules.** Any sufficiently powerful processor can carry one, on an automaton or on a person. A person can
  also be engineered for it genetically, as Feena is in one of his older games.
- **A mule is as strong as the fit** between its rider's desires and rules and what the mule is trying to do.
- **Never written:** what happens when two shards come close.

The draft agrees and adds to this. *Readings:*

- **A mule need not know, or agree.** "Recruiting" is too kind a word for what happened here.
- **Refusing is possible, but the line is blurred.** Vox asks to drive, and is refused. During the fight your body also
  moves by itself, and your hands resist the plan until you overrule them. The scene plays the fit rule as action.
- **The rider outlives the carrier.** The infiltrator was destroyed and Vox was not.
- **"Backups" need explaining.** Musashi says he has them. If he means of the spirit, a copy and a shard may be
  different things. His House Spirit also worked with others to search the city, so spirits may be able to cooperate
  at a distance without merging.
- **Emelia may not be only Emelia.** If the timeline is as it seems, Vox was already in your controller when you
  trained her against it. The draft never says so.

## The parts list against the upgrade catalog

The infiltrator is a worked assembly problem: six component groups, each with required and optional parts, legality,
and several ways to source each part. The final note says you can have stealth plus one or two of breaking, speed and
combat. The catalog describes the same shop from the side of finished capabilities.

| Parts list | Catalog | Agreement |
| --- | --- | --- |
| Infiltrator role: stealth, combat, racer and mechanic, 2 each, 8 in all | `req_controller_slots`: 1 for basic stacks, 2 for tactical combat, opening and hacking | Both make the controller the scarce resource. The list prices all four roles at 2; the catalog has two tiers |
| Independent OS, required for advanced roles | `thinking`, 3 slots, grants `independent` | Probably the same thing. The list makes it a prerequisite; in the catalog nothing requires it |
| Stealth package on the chassis, needs the infiltrator role | `cloaking`, illegal, found only by teardown; no slot cost given | Same capability. A header comment in the catalog prices it at 2 |
| Breaking kit, needs the mechanic role | `opening`, illegal, hides `repair` | Fits well: the kit passes for the legal mechanic's |
| Mechanic kit | `repair`, licensed | Same |
| Speed kit, needs overdrive and the racer role | `racing`, needs high-quality transit and power | Same shape, but the list asks for parts and the catalog for quality |
| Light and heavy weapons | `built_in_weapons`; `combat` and `adv_combat` | The list separates the weapon from the skill to use it. So does the catalog |
| Wide-band sensors, needed by most options | None | Only in the list |
| Sources: open market, black market, hijack, surplus | None | Only in the list |
| None | `passing`, `hacking`, `concealed_carry` | Only in the catalog |

*Reading:* they are two halves of one catalog. The list says what a part needs and where it comes from. The catalog
says what the result can do and what an inspector would call it. Where they disagree on numbers, neither is
authoritative.

**What it means for the story.** The job cannot be done legally: the stealth package, the breaking kit, the heavy
weapons and the infiltrator role are all proscribed. If the independent OS is `thinking`, the machine that Vox jumped
into was a thinking machine, which is the clearest place to show that the two are different.

## StoryTangl connection

| Existing rail | Proposed use and what is unproven |
| --- | --- |
| Owner-bound [assembly](https://github.com/derekmerck/storytangl/tree/main/engine/src/tangl/mechanics/assembly) | Slots, required slots, prerequisite slots and budgets cover most of the list's shape. Two things need a world rule: a kit that needs a *role*, and a controller that *supplies* the capacity others spend |
| Credential vetting | What is installed implies what must be permitted. An advanced or black-market part is evidence |
| Transactions | Buying, stealing, swapping and selling a part each move ownership, money and provenance together |
| Progression and challenges | Training a role, racing, and testing a refit |
| Sandbox schedules | Shop days, sourcing days, the weekly payment and visitors |

Their agreement on one automaton is the unproven composition. Legacy parts and credential catalogs are domain
evidence, not a runtime architecture to resurrect.

A rider is not a component. It arrives and leaves without any part changing, so it should not live in the assembly.
The processor is a component, so shop work decides whether a machine *could* carry one. (*Suggestion.*)

**Sibling.** [Faie Cities](faie-cities.md) is an earlier and darker take on the same shop, and each world is a lab
for the other. They share a pattern more than details: stories that arrive, resources assigned to tasks and kept
up, and a daily or weekly round of inspections, shop, upgrades, contests and policies.
{ref}`The comparison <wd-faie-chop-shop>` says more, and where they part.

## First playable proof

One assembly, one legal and one remediable configuration, one challenge or upgrade, and one sandbox opportunity
changed by it. Reload keeps the same components and machine. This provides a composition precedent for Patient Zero
without requiring a universal robot framework or paperdoll first. #333 has the slices.

*Suggestion:* start after the fall, not with the job. Rebuilding Emelia is one small, cheap, legal machine with a
reason to exist, and she opens the shop. The infiltrator is the stress test for later. Vox needs no mechanic in the
first proof, but the training scene should record whose controller was used, because that fact can't be added
afterwards.

A showcase expansion would add recurring people and pressures to the workshop, rather than only more mechanics
screens. Piotr, Sasha, Musashi and the weekly payment are the first of them.

## Unresolved questions

- What capability projection can serve vetting and action eligibility without storing competing descriptions of the
  robot?
- Which controller is which? The outline of the lift doesn't say whether the one that disappears is the stolen device
  or the infiltrator's own.
- Which shard is Vox, why did it want to leave, and why did it have the infiltrator destroy itself?
- Is the Musashi in the room the guildmaster, or a machine in his place? The scene shows only that he is mechanical.
- When could the player have known? A careful reader deserves some evidence before the meeting. Musashi needed
  tracers sampled across the whole city.
- What does refusing Vox cost, and what does letting it drive cost?
