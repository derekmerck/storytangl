# Conceptual Foundations

> Why the system works the way it does, and the metaphors that keep it honest.
> Package-level runtime architecture now lives in
> [`engine/src/tangl/story/STORY_DESIGN.md`](../../api/story/STORY_DESIGN.md); this page remains the higher-level
> conceptual rationale.

StoryTangl models interactive narrative as a **graph of interdependent possibilities**
that **collapses into a specific story** through traversal.  This document explains
the conceptual vocabulary behind that sentence — where it comes from, why it matters,
and how each idea maps to real machinery in the engine.

Every metaphor here earns its place by corresponding to an implemented (or
concretely planned) mechanism.  If a concept doesn't connect to code, it belongs
in the research agenda, not here.

---

## The Central Thesis

**A story is a structured collapse of possibility into experience.**

An author defines a *space* of potential narratives — characters who could meet,
events that could transpire, objects that could matter.  A reader (or player, or
algorithm) navigates that space, and the act of navigation progressively resolves
ambiguity into commitment.  What was once "the villain *could* be anyone" becomes
"the villain is Marta."  What was once "you *could* go east" becomes "you went
east, and now the west road is buried."

The engine's job is to make this collapse **auditable** (every decision is logged),
**deterministic** (the same seed and the same choices reproduce the same story;
weaker equivalences hold elsewhere, as far as the author's use of chance allows;
see working thesis 8), and **extensible**
(new kinds of narrative content and mechanics plug in without changing the core
loop).

### Why "Untangling"

The original backronym — *the Abstract Narrative Graph Library* — described the
data structure.  The working metaphor is better: the story space starts
**tangled**, a web of interdependent requirements, roles, and consequences, and
the engine's job is to **untangle** it into a single coherent thread.

This is not merely poetic.  The resolver literally walks the dependency graph,
finds nodes that satisfy open requirements, binds them, and advances the frontier.
Each step reduces the degrees of freedom in the remaining graph.  The journal that
emerges is the untangled thread — a linear narrative extracted from a
combinatorial space.

---

## The Basic Ideas

Each basic idea should fit in a sentence; one that cannot is too complicated.
These are the designer's, stated in November 2026, and the wording is
provisional.

1. **A latent space.**  A world is a latent space of possible stories.
2. **A path under constraints.**  Telling a story is picking a path through
   that space that satisfies constraints which evolve as the path goes.
3. **Searched or offered.**  A possibility can be searched for, or it can
   offer itself.
4. **Recipes and rules.**  A recipe says how to make something; a rule says
   when something holds; they are different things.
5. **Concepts, episodes, output.**  A story is made of concepts, the episodes
   that walk through them, and the output the walk leaves behind.
6. **The graph is a metaphor.**  A graph discretizes the process, suggests
   landmarks that correspond from one story to another, and can hold at once
   the progression through concepts, the progression still projected, and the
   relationships between concepts.
7. **The virtual machine is a metaphor.**  It stands for the evolutionary
   process: shape changes, state updates, output and trace, bookkeeping.
8. **Story adds vocabulary.**  The story layer names these things in narrative
   terms and adds little machinery of its own.

Two things are left vague on purpose.  How people prime the space or follow a
path, through scripting and client presentation, is specified only at the input
and output interfaces.  Mechanics, media and similar subsystems are grafted on
where stories need them; they are practical rather than timeless.

Two parts are mechanically unsettled: materialization (what exists, and when)
and jump and return (where a walk goes and how it comes back).  Both rest on a
third question, identity: what counts as the same thing.  The
[working theses](#working-theses) below are these sentences worked out.

---

## Three Models, Three Layers

StoryTangl separates *what could happen* from *what does happen* from *what the
reader sees*.  This separation is the engine's most important architectural
commitment.

### Fabula — the Possibility Space

The **fabula** is the complete graph of events, characters, places, and their
relationships — everything that *could* be narrated.  It is the "tangled" state:
a castle exists, a dragon exists, a knight exists, and there are dependency
edges encoding that the dragon guards the treasure and the knight needs a sword.

In the engine, authored fabula first lives as a compiled
`StoryTemplateBundle`: a set of structural templates (scenes, blocks, actions),
concept templates (actors, locations, assets), and dependency declarations
capturing what could be instantiated.  Materialization then turns that compiled
possibility space into one navigable runtime `StoryGraph`.

The fabula contains more stories than any single traversal will realize, just as
a chessboard contains more games than any single match will play.

**Implementation:** `StoryCompiler` → `StoryTemplateBundle`;
`StoryMaterializer` → `StoryGraph`.

### Episodic Process — the Traversal

The **episodic process** is what happens when a cursor moves through the fabula.
At each step, the engine validates the proposed move, provisions any unresolved
dependencies, applies state updates, and emits journal fragments.  This is the
resolution pipeline — the phase bus that drives the story forward.

The episodic process is where possibility collapses into commitment.  Before a
block is visited, its role slots might be open ("this scene needs *a* villain").
During provisioning, the resolver binds a specific actor to that role.  After
the block is visited, that binding is frozen — the villain is Marta, permanently,
for this story instance.

**Implementation:** `Frame.follow_edge()` → the eight-phase pipeline
(VALIDATE → PLANNING → PREREQS → UPDATE → JOURNAL → FINALIZE → POSTREQS →
advance frontier).

### Syuzhet — the Realized Narrative

The **syuzhet** is the journal — the linear sequence of content fragments that
a reader actually experiences.  It is the "untangled" thread: prose paragraphs,
character descriptions, choice prompts, media references, emitted in the order
the traversal produced them.

The syuzhet is presentation-agnostic.  The same journal can be rendered as
terminal text, a rich web page, or an ebook.  Fragment types carry semantic
roles (narrative content, dialog, choices, media).  Presentation advice travels
with them as optional hints that a client may honour or ignore.
The service layer translates fragments into a specific presentation format based
on client capabilities.

**Implementation:** an `OrderedRegistry` of `BaseFragment` subclasses
(`ContentFragment`, `ChoiceFragment`, `MediaFragment`); service-layer render
profiles transform fragments for specific clients.

### Why This Separation Matters

The same fabula can produce radically different syuzhets depending on:

- **Player choices** — different traversal paths through the structural graph
- **Provisioning outcomes** — different actors cast into the same roles
- **Discourse rules** — different ordering, focalization, or pacing applied to
  the same underlying events (planned, not yet implemented)

This is not a theoretical nicety.  It means you can test structural properties
(reachability, completability, role satisfaction) against the fabula *before*
any traversal happens, and you can reproduce a specific walk from its starting
configuration and its choices (see Determinism and Replay).

## Working Theses

The sections above say what the project believes about stories.  The package
design notes say how the code works.  This section is the argument between the
two: what each belief commits the design to, how far the implementation
realizes it today, where the two still disagree, and what would count as
evidence either way.

These are propositions, not rules.  Each can be sharpened, narrowed or
dropped when an experiment says so, and a new one can be added without
ceremony.  They are not all the same kind of statement, so they are grouped by
what they are:

| Group | Kind of statement | If it turns out wrong |
| --- | --- | --- |
| Vocabulary | a model of what there is | revisit the ontology |
| Unifications | a claim that two things are one | check whether the difference is real |
| Commitments | a choice about how the engine is arranged | ask whether the choice or the code is at fault |
| Hypotheses | a property we expect to hold | treat a failure as a counterexample worth studying |

They were stated by the designer during a whole-project review in November
2026.  The "today" and "tension" entries describe the implementation at that
time and will date; the package notes and the issues that own each area are
the live record.

### Vocabulary

#### 1. A story space is ordered in four steps

**Thesis.**  The three models above are four levels once the possibility space
is split into what is authored and what is instantiated.  Each level adds order
to the one before it.

| Level | What it is | Order |
| --- | --- | --- |
| World | templates and rules | none |
| Story graph | one grounded configuration of that space | relations only |
| Episodic process | the walk through the traversable concepts | partial |
| Journal | what was told | total |

The episodes mediate between the linear journal and the non-linear story
graph, which is itself one configuration of the ambient story space: like using
a graph to order data with a heapsort.

**Why.**  The space of possible stories is not any one story, and a story that
happened is not any one telling of it.

**Consequence.**  Each level owns different information and is produced by a
different operation: compiling makes a world, materializing grounds it, walking
orders it, telling linearizes it.  A client can re-present a journal without
reconstructing the walk, and a walk can be studied without its telling.

**Today.**  The four operations are separate in the code.  Journal fragments
are stored apart from the graph, each still pointing at what produced it.  They
were once leaves on the episodes themselves, read out by walking; they moved
for size and so that state can be compared without the telling.

**Tension.**  The order belongs to the walk, not to the authored graph: hubs
and self-loops make the authored traversable graph cyclic.  "Fabula" has been
used for both of the first two levels.

**Evidence.**  The full tree, world to fragment, reassembled from a saved
story.  A journal re-voiced from its sources without walking again.

#### 2. Everything in a story graph is a concept

**Thesis.**  Any node in a story graph is a **concept**.  A traversable concept
is an **episode**: one is a block; a group is a scene, which is primarily a
scope for shared names.  Concepts that are not episodes are mostly a **person,
place, or thing**, bound through roles and settings or tracked as single
tokens or fungible holdings.  Themes, arcs and motifs are the same kind of
concept, contributing narrowly through their relationships to others.

**Consequence.**  Narrative vocabulary should be a naming of the base
structures, not an addition to them.

**Today.**  It is.  The story-layer classes are thin, and what each adds is a
contract for how a bound thing appears to templates.

**Tension.**  A place can be an episode one stands on, as in a cave adventure,
or a setting a scene binds, as in a calendar of events.  Both lowerings exist
and the choice is made per world.

**Evidence against.**  A kind of concept that cannot be expressed without new
base machinery.

### Unifications

#### 3. Imperative and declarative are two readings of one rule

**Thesis.**  A world can be written in the manner of a gamebook: *if this and
this, then go there*.  It can be written as a model: *this is what can be
reached when that and that hold*.  These are the same rule read from either
end, and a world may be made entirely of either.  Both exist because episodes
beg for the if-then form, while most concepts do not need to be ordered.

**Consequence.**  Materialization is assembly of what was declared, so that it
can be walked.  Eager materialization assembles everything; provisional
materialization assembles what is here and coming up.  A template is an
affordance for the provisioner, and reads as an imperative only because it is
created on demand.  Assembly should therefore be repeatable: the same
declarations against the same state change nothing.

**Today.**  Authored actions, roles, settings and media needs all lower to the
same kind of requirement-bearing edge.  Eager and provisional creation are one
pipeline with two switches.

**Tension.**  Identities given at creation are not determined by the
declaration, and some generated edges are rebuilt with new identities, so
assembling twice is not always a no-op.  The worlds in this repository are
almost all written in the imperative reading, so the claim that the two
readings are one has not been put to a test.

**Evidence.**  Planning the same node twice against unchanged state leaves the
graph unchanged.  One story written in both readings reaches the same states.
The second is worth building before the declarative operators are settled,
not after: what has to be wired by hand in the declarative version is the
finding.

#### 4. Pull and push are one link seen from either end

**Thesis.**  An open link is an edge with one end fixed and a requirement
describing the other.  A **dependency** is fixed at the one that needs
something, and pulls.  An **affordance** is fixed at the one that offers
something, and waits.  A **fan-out** is a set of dependencies generated at a
node, reaching for nearby satisfiers.  A **fan-in** is the set of latent
affordances, created when their scope is entered, that can offer themselves on
a node: home offers *go home*, a character offers *call her*.

**Consequence.**  Menus, location hubs, scheduled events and game moves are
the same thing at different coordinates, and should not each need their own
machinery.  See [AFFORDANCE_MODEL.md](../planning/AFFORDANCE_MODEL.md).

**Today.**  The pull side is one mechanism, and media re-uses it unchanged.

**Tension.**  The push side is not yet a shared operator.  Each kind of hub
projects its own offers.

**Evidence.**  One mechanism serving a menu, a location and an arrival at a
site, with no code particular to any of them.

### Commitments

#### 5. Shape changes in provisioning; state changes around the telling

**Thesis.**  **Shape** should change only during provisioning.  **State**
should change during update or finalize when possible.  The **telling may
change state on what it is talking about**: a speaker's attitude as it moves
through a conversation, whom they are addressing, what has been introduced to
the reader.  It should not bring new concepts into being.

**Why.**  There are two update phases because of prose.  If the text says the
player drops the sword they are carrying and the sword has already been
dropped, the text can no longer say what happened.  So the drop is recorded
after the telling, and the telling reads the starting state.

**Today.**  The phases are ordered this way.  Introducing a character changes
what the narrator knows, during the telling.

**Tension.**  A call that re-enters its caller tells the caller again, so a
change made in the telling that is not idempotent is applied twice.

A speaker's attitude shows the commitment at small scale.  The intended
arrangement has one authority: the actor holds its attitude, and whatever
tells or shows a line asks the actor for it.  An actor with no attitude offers
none, and a look or a voice that has no variant for it uses its ordinary
form.  An attitude noted beside a line of dialog is then a change to the
speaker, not a second place the attitude lives, and it persists past its own
line until something changes it again.  Today the attitude is read only from
the note and the actor is never asked.  An actor's attitude and how a line is
performed are different things, but the base actor does not model them
separately: in this representation a cheerful line from an angry speaker makes
them cheerful, and the next line can make them angry again.  That is a
limitation of the representation, not a rule about narrative.  An actor with a
deeper model, an attitude that depends on whom they are addressing for
instance, is a richer actor class, not a second carrier in the text.

**Evidence.**  Reading a journal that has already been committed changes
nothing.  A case where the telling genuinely has to change shape would count
against the proposition.

#### 6. A container is a scope first and a navigation unit second

**Thesis.**  A container answers two questions under one name.

| Role | What it answers |
| --- | --- |
| Scope | who and what is shared here |
| Navigation unit | where a walk enters and leaves |

Scope is the origin and the primary meaning: assign a villain to *this* scene,
refer to them by name in the content, and if they are recast every episode in
the region knows.  The navigation role accreted because scopes are jumped into
and out of.

As a navigation unit, a container has one source and one sink.  The source
sets up wherever the walk should land and forwards it there.  The sink
finalizes the container and forwards the walk out, back or onward.  Entered at
the source and left at the sink, a whole container is a single node at the
next level up, and the whole story is the outermost container.  An intended
ending is a sink; running out of choices anywhere else is a softlock.

**Today.**  The scope half works as described.  Of the navigation half, entry
is used.

**Tension.**  The exit is not used, authored edges cross container boundaries
directly, and nothing records that a story has ended.  The navigation half is
partly a hypothesis: that a graph can be given one source and one sink does
not show that passing through them has the right effect for direct links,
nested scenes and hubs that are re-entered.

A scope boundary is not automatically a traversal boundary, and several open
questions meet where the two are confused.  They are one question asked from
different sides: *what does it mean for a destination to be admissible,
provisioned and entered across a scope boundary?*

- **Reasons to jump.**  One mechanism serves a shared introduction or ending,
  a nested conversation, an interjection, an excursion from a hub, a redirect
  between scenes and a scene that is re-entered.  Each wants something
  different on arrival and on return: continue after the edge that was taken,
  plan the caller afresh, or do not come back.  Whether jump, resume and
  re-enter are enough to say all of these is untested.
- **Readiness.**  A jump can land outside the current scope and beyond what
  has been provisioned.  What must already exist there, and who assembles it,
  is not stated.
- **Donation.**  A concept can offer an action.  How a concept offers a whole
  contained episode, one that may not be materialized yet, is not stated
  either.
- **Leaving.**  What passing through the sink guarantees about completion and
  cleanup, to the caller and to the level above.

It may be that source and sink are a way of *viewing* a container as one node
and not a requirement that every edge physically pass through them.  A check
that reports where edges cross a boundary directly is then a way to look, not
a finding that a world is wrong.

**Evidence.**  Two worlds in which setup and cleanup placed at a source and a
sink replace wiring at every entrance and exit.  A table of the reasons to
jump against the behaviour wanted on return, each row expressed with the
existing operations or shown to need another.

### Hypotheses

#### 7. Story is shape; the rest is appearance

**Thesis.**  Story is what affects the shape of, and the path through, a story
space.  Prose and media refine appearance and presentation; voice and point of
view belong to them.  Mechanics are different in kind: a mechanic can change
story state, what is available next and which paths can be reached.  Story
owns the common model of cause and traversal, and a mechanic is an optional,
domain-specific operation that takes part in it.  What a mechanic adds beyond
that, its dressing and its interaction, is appearance.

The same test applies to a single state.  Two states belong to the same
**equivalence class** when nothing downstream can tell them apart: leaving a
room and returning with nothing changed is no move at all, and picking
something up now or later is the same if nothing depends on when.  (The term
follows Andrew Plotkin's *PlotEx* {cite}`plotkin_plotex_2012`.)

Games here are storytelling affordances.  They may be fair, and a fair game is
a good first step, but an author must be able to put a thumb on the scale to
any degree.  Chance should dress an outcome more often than decide it.

**Today.**  The package boundaries roughly follow the line.  Merging outcomes
that nothing can tell apart has been built once, in a world's own compiler.

**Tension.**  The engine has no way to compare two story states.  At what
scale "tell apart" is judged is open.  Presentation hints have accumulated
mechanism that is neither shape nor portable appearance.

Media and prose are both appearance, and media has the fuller arrangement: a
need is stated, candidates are authored or generated, one is selected, and it
is identified by what it was derived from.  Prose could be arranged the same
way, which would make two tellings of one event directly comparable.  The
symmetry is named here and the machinery is not adopted: prose has no request
object or selection step, and should not gain one only because media has
them.

**Evidence.**  Replacing the prose, the media, or the dressing of a mechanic
leaves the reachable equivalence classes unchanged.

See [Shape, Appearance, and Narrative Rendering](#shape-appearance-and-narrative-rendering)
for the joint-model research extension and its limits.

#### 8. A walk is reproducible up to an equivalence

**Thesis.**  Two walks can differ in seed, in choices, or in both.

| | Same choices | Other choices |
| --- | --- | --- |
| **Same seed** | **Self-similarity.** The story is strictly the same. | State and concept names may be similar; nothing is guaranteed. |
| **Other seed** | **Other-similarity.** Locally similar, up to a point. | Almost always different. |

How far other-similarity reaches is an authoring choice.  Chance only in state
(names, looks, voices, who plays which role) keeps the shape the same.  Chance
in shape, such as a random walk beside a cliff, keeps the stories the same only
up to the point where they diverge.  A world with no chance at all makes the
other seed irrelevant, and a world whose shape and state depend on neither
chance nor the reader's choices is the same story in all four cells.  In every
cell the telling can still differ: the journal might be in French.

**Today.**  Self-similarity holds within one saved story.  "Determinism and
Replay" below says what supports it.

**Tension.**  Two stories from one world share no identities and nothing
compares their states, so other-similarity cannot yet be checked.  Chance
inside some mechanics is not drawn from the story's own generator, which breaks
even self-similarity there.  Nothing records whether a draw decided state or
shape, so the engine cannot say how far a world's other-similarity reaches.

"The same" has several meanings, and the thesis cannot be checked until one
is chosen.  They are distinct relations, not steps on one scale: two things
can share an identity and differ in state, or share bytes and differ in role.

| Relation | The question |
| --- | --- |
| Nominal | same declared kind and label? |
| Provenance | same originating declaration or template? |
| Construction | same template and the same effective parameters? |
| Identity | the same continuing thing? |
| Value | the same relevant data now? |
| Content | the same wrapped content, by digest? |
| Observational | can a stated set of readers tell them apart? |
| Behavioural | can any continuation tell them apart? |

Each matters somewhere: reattaching a rebuilt edge wants construction, a media
file wants content, merging outcomes wants the last two.  The engine's general
equality is value, computed by serializing.  An identity derived from the
declaration would supply construction and no more, and must be a fingerprint
of how a thing was made, not of what it has since become.  The observational
relation needs its readers named: what one walk did not read, another branch
may.

Templates and the things made from them need four of these relations, each with
its own owner and its own id:

| Relation | The question | Owner | Id derived from |
| --- | --- | --- | --- |
| Definition (content) | what shape: content, roles, conditions? | world | its content, including its children's definitions |
| Declaration (provenance) | where it was authored, and so where it is admissible? | world | its parent's declaration and its own label |
| Instance (construction) | which realization of a template? | story | the template, the live receiver it was requested at, and the existence inputs |
| Instance child (construction) | which part of that realization? | story | the instance and the child's declaration |

A template works like a function, and an instance is one application of it.
One lair template can make a lair near each town, with its dragon role cast
differently each time.  The template decides which bindings are existence
inputs.  If the dragon is an existence input, each dragon has its own lair; if
the town is, each town has one lair and the dragon is state inside it.  An
application with the same existence inputs is the same instance, so
re-provisioning finds it and reuses it.  Admissibility walks declarations: is
this template allowed here?  Runtime scope walks instances: what does this
sit in?

Ids never form a cycle, because each kind of id is derived in only one
direction.  A definition is derived from its children's definitions, upward.
A declaration or instance child is derived from its parent's id and its own
label, downward, and contains no content.  When a member needs locality, it
refers to its scope by label, resolved at wiring, or by its parent's
declaration id.  It never refers to its parent's content.

An eagerly built world is the degenerate case.  Every declaration is applied
once, at its own site, at setup, with no free arguments, so all four relations
collapse onto the declaration tree.  The engine was built eager-first, and
single-parent group membership, labels that are paths, and one runtime node
per template come from that shortcut.  The general model is lazy.  Eager is
the policy of instantiating every declaration where it is declared, with the
graph as the instance root, so each node's id is its instance child id under
the graph.  "Eager-world inheritances" in
[AFFORDANCE_MODEL.md](../planning/AFFORDANCE_MODEL.md) lists where these
shortcuts live, the witnesses for them, and the lookup rule that retired the
first three.

**Evidence.**  With the same choices and another seed, a world whose chance is in
state only passes through the same sequence of shape classes, and a world with
chance in shape does so up to its first shape-deciding draw.  A comparison of two states or walks that states which
relation it used and, where they differ, names the reader or the next step
that tells them apart.

### How these change

These propositions guide work on the engine.  Authors and plugins may do
unsupported things; the engine does not guard against that.

When an implementation collides with a proposition, decide whether the problem
lies in the implementation, in the proposition, or in its scope.  Prefer the
smallest coherent revision, and keep neither the abstraction nor the code
merely because it came first.  Sometimes that is a narrow exception; sometimes
several exceptions together show that the generalization was wrong.
[CANON_AND_REALIZATION.md](../CANON_AND_REALIZATION.md) describes the method.

A tension entry names a question so that it is not lost.  It approves no
mechanism and schedules no work; whether and when anything is built is decided
in the issue that owns the area.

---

## Concepts As Continuity Anchors

The practical motivation for the graph is continuity. Branching authoring tools
make it easy to accumulate scattered booleans such as `met_dragon`,
`has_special_sword`, or `helped_pirate`, then forget which later passages should
read or update them. A story developed in phases can therefore contradict its
own earlier events even when every local branch is individually correct.

StoryTangl instead encourages authors to reify a recurring noun as one durable,
addressable concept. The person, sword, dragon, robot, permit, or place persists
as the same graph-owned thing wherever it reappears. It can carry current state,
participate in relationships, retain committed interaction history, contribute
affordances, and project its own context-sensitive description. Later content
queries or gathers that concept rather than reconstructing it from a collection
of passage-local flags.

Different kinds of continuity still belong in different places:

| Question | Continuity surface |
| --- | --- |
| What is this thing currently like? | Concept state, facets, components, and managers |
| What is it wearing or carrying? | Durable assignments, holdings, or other relationships |
| How does this person regard another? | Actor-to-actor relationship state |
| What committed interaction occurred? | Ledger history, receipts, and consequent concept/relationship mutations |
| What did this concept previously contribute or say? | Derived query over attributed journal fragments |
| What has this narrator identified or disclosed? | Concept-local narrator knowledge |
| Where did this runtime concept or binding come from? | Template, provisioning, and projection provenance |

Prefer derived history queries over cached summary flags when the journal
already contains the answer. Attributed dialog fragments retain stable speaker
identity, and other fragments retain source and origin provenance. The first or
last thing a dragon said can therefore be recovered from the ordered journal;
it does not need `dragon.first_line` and `dragon.last_line` fields that can drift
away from the realized story.

Descriptions are derived views over those facts. A person's prose can mention
the current outfit and relationship posture; a weapon can render as "a sword"
before identification and "Glamdring" afterward; a mobile actor can contribute
different interactions after an earlier encounter. The prose is not another
authoritative copy of the state it describes.

This distinction also prevents several seductive category errors. A dragon
being considered or bound by the planner is not the same as the dragon meeting
the player. A dragon appearing in disclosed prose or a visible choice can change
reader or narrator knowledge without changing the dragon's knowledge. Only a
committed diegetic interaction should establish that the dragon recognizes,
likes, fears, or remembers the player. Planning provenance, disclosure state,
and world relationships may inform one another, but they are not interchangeable.

Durable concepts do not eliminate authorial responsibility or infer facts that
were never recorded. They make consequences composable. When an interaction is
expressed through a semantic operation and receipt, a later mechanic can begin
responding to that operation without teaching every earlier passage a new
boolean. If an old event recorded only prose, recovering its missing semantics
still requires an explicit migration or reinterpretation.

---

## The Compiler Metaphor

The fabula/episodic/syuzhet separation maps directly to a compiler pipeline:

```
Source:       YAML, Twee, passages, document vaults, ...
                 ↓ codec-owned structural decode
Cardinal:     portable story mapping
                 ↓ compile              ↑ deterministic decompile
Fabula IR:    StoryTemplateBundle / compiled template graph
                 ↓ traverse + resolve
Syuzhet:      Journal fragments
                 ↓ render
Presentation: CLI / Web / PDF / ...

Cardinal data  → codec-owned encode → normalized source artifacts
```

Like LLVM's intermediate representation, the story graph is a **universal
substrate** that captures narrative intent while abstracting away both the
source format and the target medium.

This is why interchange between interactive-fiction formats is architecturally
natural: a Twine file and a StoryTangl YAML script are different projections
through the same cardinal boundary. The compiled graph does not care where its
content came from, while each codec remains responsible for reporting what its
source representation preserved, normalized, approximated, or could not
express.

And like a compiler, the engine's phases are **deterministic, ordered passes**
over the IR.  Each phase has a defined contract (what it reads, what it may
mutate, what it returns).  The pipeline is auditable because every phase
produces receipts.

**Implementation:** `StoryCompiler.compile()` (front-end) →
`StoryTemplateBundle` (IR) → `StoryMaterializer.create_story()` +
`Frame.follow_edge()` phases (back-end passes) → `Journal` (output).

---

## Narrative Debt and Credit

When the episodic process recruits a concept — say, casting an actor into a
role — but the journal hasn't yet introduced that concept to the reader, the
story carries **narrative debt**.  The reader doesn't know who Marta is yet,
even though the engine has already committed to her as the villain.

Conversely, when the journal introduces a concept before it becomes
structurally necessary, the story holds **narrative credit**.  Mentioning the
gun on the wall in Act I creates credit that Act III's crisis may draw down.
(Chekhov knew this, but didn't have a dependency
graph.)

This maps directly to the provisioning system:

- **Narrative debt** comes in three kinds, which are paid differently:
  - *open*: the role slot is unfilled, so the story itself doesn't know yet
    (an unsatisfied dependency edge);
  - *concealed*: the slot is filled, but the viewpoint character doesn't
    know who fills it;
  - *untold*: the character may know, but the journal hasn't told the
    reader yet.

  Only provisioning pays the first kind.  The second is paid when the
  character comes to know, and the third when the reader is told.  A
  mystery can hold the second while paying the third: the reader is shown
  the culprit and the detective is not.
- **Narrative credit** = a concept published to the namespace before any
  structural node requires it (foreshadowing, world-building)
- **Debt resolution** = the journal handler that emits an introduction
  fragment when a newly-bound concept first appears in rendered output
- **Bankruptcy** = a structural dead end where required concepts cannot be
  provisioned (a softlock, which formal verification should catch)

A well-structured story balances its narrative books: debts are incurred
strategically (mysteries, in medias res openings) and resolved before they
become confusing.  The engine's dependency system makes this balance
*mechanically visible* — you can query the graph for outstanding debts at
any point in the traversal.

---

## Superposition of Possible Stories

Forward-looking: this is conceptual design for a future constraint authority
over the fact ledger, not a fully implemented subsystem today.

StoryTangl can also be understood as maintaining a **superposition of possible
stories**.  A linear narrative fixes beginning, middle, and end before the
reader begins.  A traditional branching story pre-considers many deterministic
paths.  A more dynamic story can instead begin with a field of compatible
latent truths: possible motives, identities, relationships, role assignments,
symbolic meanings, future beats, and story arcs.

Traversal collapses that field gradually.  Each journaled disclosure removes
some possibilities and strengthens others.  What has been disclosed to the
reader becomes hard to revise; what has only been assumed by planners,
handlers, or hidden state can remain soft.  If an unexpected choice or event
occurs, the engine may retcon any still-unobserved soft truth so the new beat
fits the evidence already fixed in the syuzhet.

This suggests a useful distinction:

- **Observed truth**: fixed within one realized journal because it has appeared
  there or has been explicitly committed by the runtime ledger.
- **Committed hidden truth**: fixed internally, but not yet disclosed.
- **Soft truth**: provisional assumptions used by planners or authorities, but
  still revisable if the story can re-solve coherently.
- **Potential truth**: candidate explanations, identities, motives, roles, and
  payoffs still available in the design space.
- **Contradicted truth**: no longer available unless reframed as dream, lie,
  rumor, hallucination, mistaken identity, fiction-within-fiction, or another
  explicit interpretive move.

Under this model, retcon is not cheating.  It is a controlled narrative
operation over soft truth, constrained by the observed ledger.  The design goal
is not to make every possible hidden fact mutable forever.  It is to know which
facts have become accountable to the reader and which facts remain negotiable.

A tooling-level retcon can go further by producing a revised realized journal:
replay the same path against corrected state, regenerate affected attributed
fragments, and preserve tombstones or replacement lineage for the old version.
That does not make observed truth soft inside the original history; it creates
an auditable new revision of that history.

### Latent Hooks and Foreshadowing

Foreshadowing is retrospective.  A disclosed element becomes foreshadowing only
when a later payoff makes the earlier disclosure matter in hindsight.  Until
then, the same element may be ordinary world-building, atmosphere, a motif, a
red herring, or unused texture.

The gun on the wall is therefore not inherently Chekhov's gun.
At first it is a **latent hook**: a disclosed story element with possible
affordances and meanings.  If Act III needs a threat, crime, clue, inheritance
dispute, family memory, or ironic accident, the gun can be promoted into payoff.
If no compatible future beat calls for it, the gun remains world-building.  If
too much salience was spent on it, the story may need to pay it off, deflate it,
or intentionally reclassify it as misdirection.

This gives future planning systems a concrete question to ask:

- Which disclosed hooks remain latent?
- Which hooks are compatible with the current telos and emerging story arc?
- Which hooks have accumulated enough salience that they should pay off,
  invert, or be deliberately retired?
- Which proposed twist can be supported by earlier disclosures without
  violating the observed syuzhet?

The implementation implied by this section is not present yet.  It points
toward a future constraint authority over the fact ledger: hard disclosures,
soft assumptions, latent hooks, morphology/genre constraints, and authorial
telos would be solved together before the next beat is reduced to journal
prose.

---

## Landmarks in Story Space

The graph's nodes are **landmarks** — fixed points of authored narrative
content.  Between them lies interpolation territory: template-driven text,
procedurally selected details, contextual descriptions drawn from the
namespace.

The density of landmarks determines the confidence of the narrative:

- **Dense landmarks** (many authored blocks, specific dialog) → a tightly
  controlled experience, closer to a traditional novel or visual novel
- **Sparse landmarks** (few key scenes, procedural connections) → a more
  emergent experience, closer to a tabletop RPG or roguelike narrative
- **Mixed density** → the typical case, where critical plot points are
  densely authored and transitional content is procedurally generated

This is the "authoritative nonsense" principle: between landmarks, the engine
generates confident, detailed-sounding descriptions through vocabulary banks
and templates.  The same mechanical seed ("roll on the tavern atmosphere
table") renders through different thematic vocabularies to produce genre-
appropriate prose.  The reader experiences *specificity*; the author only
wrote *structure*.

**Implementation:** Template registries with scope-based selection; vocabulary
banks as namespace contributors; render handlers that interpolate authored
content with contextual detail.

---

## Parametric Story Space

Stories exist in a low-dimensional **parametric space** defined by structural
properties: protagonist agency, dramatic tension, stakes, pacing, moral
complexity.  These parameters are the *controls* of the narrative — the
knobs an author or algorithm can turn.

The fabula graph encodes specific points in this space.  Different traversals
through the same fabula trace different curves through the same parameter
space.  A path where the player always cooperates traces a different
tension curve than a path where the player always defies authority.

This parametric view enables several capabilities:

- **Similarity metrics** — quantify how "different" two story paths are by
  measuring distance in parameter space
- **Interpolation** — generate a story "between" two known paths by
  blending their parameter trajectories
- **Style transfer** — project the same parameter trajectory through
  different thematic vocabularies ("tell this tension curve as noir" vs.
  "tell it as comedy")
- **Verification** — check that all traversals through a fabula stay
  within acceptable bounds on critical parameters (e.g., tension never
  drops to zero, agency never becomes illusory)

The key insight: because the parametric space is defined by the graph
structure (not by the prose), it provides **ground truth** for controlled
experiments.  You can manipulate a clean semantic model and observe how
it projects into narrative — unlike LLM-based approaches where the
parameters and the prose are entangled.

**Implementation status:** Parametric space is conceptually defined but
not yet instrumented.  The graph structure *implies* these parameters;
extracting them requires analytics tooling that is on the research
roadmap.  See the research agenda for "Narrative Shape Space" directions.

---

## Shape, Appearance, and Narrative Rendering

*Research addendum to working theses 1, 5, 7 and 8 and Parametric Story
Space. This sharpens the representational analogy; it defines no new runtime
contract.*

The more general thesis is that an experienced narrative is a **realization
of a fabula under particular traversal and discourse rules**, not the fabula
itself. The graph is a useful discretization of that space, not a claim that
all stories are intrinsically graphs. The source might equally be a
passage graph, a simulated history, a set of dramatic constraints, or an
interpretation of an existing text. Its representation must be adequate
for the operations we expect of it; arbitrary source formats are not
automatically executable or semantically equivalent.

In the rendering analogy, we have an embedding of selected narrative
structure into an experienced medium. "Embedding" here is an informal
claim about realization and correspondence, not a mathematical assertion
of injectivity, metric preservation, or invertibility. A telling can omit
events, conceal identity, change order or compress duration; distinct
histories can produce indistinguishable tellings. Conversely, the same
history can admit very different tellings. In an interactive work, the
presentation and available interactions affect the reader's next choice:
the whole experience is a feedback process, not just a projection of a
finished story.

### Geometry-first and observation-first models

Computer graphics provides a more precise analogy than the opposition
between authored and emergent stories. A geometric renderer explicitly
represents the surfaces and material relationships that govern appearance.
A sampled-field renderer can instead retain observations and recover
only as much geometry as the task requires.

Levoy's [*Display of Surfaces from Volume Data* (1988)](https://graphics.stanford.edu/papers/volume-cga88/)
is an instructive intermediate case. A reconstructed medical volume is a
sampled spatial field: local gradients can serve as approximate surface
normals, voxel values and classification functions can suggest material
boundaries, or explicit isosurfaces can be extracted when useful. Explicit
surface topology is not a prerequisite for visualization. His UNC
[dissertation (1989)](https://graphics.stanford.edu/papers/volume-dissertation/)
also considers mixtures of analytic geometry and sampled data. The
[radiation treatment planning work (1990)](https://cs468.stanford.edu/papers/radtreatplan-vbc90/)
combined anatomy, dose contours and analytic beam geometry in the same
visualization. This lineage is particularly resonant with the designer's
subsequent work in UNC radiotherapy visualization.

Levoy and Hanrahan's [*Light Field Rendering* (1996)](https://graphics.stanford.edu/papers/light/)
moves further toward observation-first rendering: novel views can be
resampled from directional radiance observations without explicit depth
or object correspondences. CT/MR volumes and optical light fields are not
the same mathematical object (spatial scalar field versus directional
radiance field); the analogy is their ability to render without first
recovering a discrete surface model. Monte Carlo evaluation is orthogonal
to this representational choice: sampled radiance can itself come from
stochastic transport over geometry. The later resampling operation need
not solve transport again.

| Geometry-first emphasis | Observation-first emphasis |
| --- | --- |
| Explicit objects, boundaries, constraints | Sampled evidence, implicit structure |
| Correspondence makes extrapolation and intervention tractable | Direct observations avoid premature structural commitments |
| Incorrect models bias the result | Sparse or ambiguous samples limit the result |
| Symbolic fabula and role-bound episodes | Simulated traces, authored passages, learned discourse |

Neither pole is sufficient in general. An explicit model is a useful
compression and regularizer, not necessarily a more truthful description;
an observation-first account does not imply that there is no underlying
structure. A statistical language model may encode narrative regularities
implicitly without exposing a reliable, editable causal model.

### Coupling shape and appearance

The enduring contribution of Cootes, Edwards and Taylor's Active
Appearance Models {cite}`cootes_active_2001` is the relationship between
the representations, not just the particular statistical techniques:
corresponding shape landmarks establish a common reference frame for
appearance variation, appearance informs shape fitting, and their
correlations are modeled jointly. The analogy to narrative is bidirectional.

- Given a structural configuration and discourse rules, what realizations
  express it convincingly?
- Given prose or a realized trace, what structural configurations could
  account for it?
- Given a desired dramatic situation, what admissible history would support it?
- Given that history, does its telling actually convey the intended situation?

An author can iterate between interpretation, constrained construction,
execution and realization rather than treating one representation as a
one-way compilation target. The
[Specialized Projections](SEMANTIC_PROJECTIONS.md) principle and the
{ref}`Causal Spine and Narrative Grafting <wd-causal-spine>` seed already
describe bounded instances of this workflow. The AAM analogy does not
establish that narrative has a low-dimensional linear shape space, that
its landmarks have unique correspondence, or that literary quality is
measurable by a universal residual. A parametric story space is a
hypothesis about useful descriptors, not ground truth independent of
the selected abstraction and the reader's interpretation.

### Constrain the predicament; sift the history

Story sifting {cite}`ryan_curating_2018,kreminski_felt_2019,kreminski_winnow_2021`
recognizes significant patterns in simulated history and supports their
subsequent telling. The forward approach can resemble Monte Carlo
storytelling when we generate many candidate histories hoping some exhibit
interesting stakes. That is a valid approach, but sifting need not be
random or retrospective only, and simulation need not start from an
undirected sample of all possible worlds.

The complementary construction problem is to seek a configuration that
already admits a dramatic situation: incompatible obligations, a contested
role, a concealed affiliation. Let reusable affordances and independent
actor preferences determine its consequences. Use the same characterization
of a situation, where possible, to recognize its occurrence and guide the
construction of its preconditions. Sifting can then discover the significance
of the actual history, not manufacture facts that did not occur.

An immersive sim offers improvised solutions to authored problems through
composable world rules. The narrative counterpart is to provision the
problem at the level of dramatic requirements rather than prescribe every
event. A betrayal could be a desired dramatic landmark without committing
its participants or precise circumstances prematurely. This is not a
license to force the betrayal regardless of play: honor prior commitments,
supply credible antecedents, and permit an alternate realization or an
honest failure to satisfy the requirement. Otherwise flexible casting is
merely concealed railroading.

Genre conditions this correspondence. What matters mechanically should
also matter dramatically; the administrative procedure in *Papers, Please*
{cite}`pope_papers_2013-1` is its central moral predicament, not a reward
gate before the story.
Interactions need not be competitively fair, and authors may deliberately
bias their outcomes (thesis 7). The intended experience of agency does not
require sovereignty over the story, but the reader's actions must retain
intelligible significance. A coherent short traversal may leave most of
a world's authored possibilities unexperienced. Unvisited or foreclosed
possibilities are not necessarily waste; reuse should economize on
structure while preserving the specificity of its cast and realization.

### Discourse as a transfer function; provisional structure

A volume-rendering transfer function makes selected properties of the
same data salient. Similarly, focalization, selection, ordering, pacing
and presentation can emphasize different aspects of one committed
history. In *Routine Maintenance*, the Computer's favorable performance
report and a worker's account of institutional failure can arise from
the same events without becoming competing accounts of what actually
happened in the runtime. The report may be mistaken; its attribution and
the facts underlying it should remain distinct. This is a metaphor for
discourse, not a proposed continuous narrative field or transfer-function
API.

Premature segmentation also loses information. Affinity, familiarity,
dependence, trust and attachment are different observations or modeled
relations. A sequence of cooperative exchanges may suggest a relationship
without establishing romantic interest. A historical pattern may become
an explicit concept when supported and useful for future planning, but
recognizing a pattern is not itself a diegetic state transition. A new
commitment belongs on ordinary provisioning or update paths, not in
a retrospective renderer. The accidental beloved casting in *Dragon's
Dogma* (see Capcom's [2012 affinity and romance guide](https://news.capcomusa.com/lets/browse/dragons-blogma-affinity-and-romance))
is a caution about treating a proxy as a semantic role; in
bureaucratic farce a fictional administrator can intentionally make that
error without the engine endorsing it.

### Selection, combination and the literary antecedent

There is a parallel intellectual lineage in literary theory, independent
of the graphics analogy. In Roman Jakobson's
*Two Aspects of Language and Two Types of Aphasic Disturbances*, in
*Fundamentals of Language* {cite}`jakobson_fundamentals_1956`,
the two organizing operations of language are selection and substitution
(the axis of similarity, associated with metaphor), and combination and
contexture (the axis of contiguity, associated with metonymy). David
Lodge's *The Modes of Modern Writing* {cite}`lodge_modes_1977`
extends the distinction into literary analysis, treating the relative
emphasis on these poles as a way of characterizing modes of writing.

This is a direct antecedent to the designer's conceptual vocabulary:
conceptual landmarks identify the things that can be recruited into a
narrative; role relationships specify how they fit together. The open
edge is an especially useful expression of the distinction: a
relationship may be specified before one of its participants is known.
A role establishes a space of possible substitutions; binding a
particular participant establishes a particular combination. The
requirements of the combination help determine which substitutions
are admissible, and the consequences of selecting one participant may
change the available combinations downstream.

For example, a pursuer, a petitioner and a protector are structural roles
in a dramatic situation. Which existing concepts can fill them depends
on their histories and relationships as well as their types. Replacing
the protector with the petitioner's estranged sibling preserves a role
but changes the meaning of the episode; establishing a betrayal between
the same two people changes the relational structure. These are not
independent axes of variation.

The analogy is operational rather than a literal identification of
nouns or nodes with metaphors, and edges with metonymies. Selection can
apply to relations as well as entities; combination is not necessarily
causal or temporal, and resemblance alone does not establish role
compatibility. Jakobson and Lodge offer a vocabulary for understanding why
both axes matter. StoryTangl adds explicit requirements, contextual
provisioning and a committed history against which the adequacy of a
combination can be tested.

### One traversal, several observations, several scales

Levoy's 1988 volume-rendering work offers a more specific precedent
than treating discourse as a transfer function. Classification, shading
and compositing are distinct computations over sampled evidence.
The same viewing trajectory can be sampled and interpreted in different
ways and at different resolutions:

| Observation along a ray | Corresponding narrative operation |
| --- | --- |
| Detect an isovalue crossing or a strong gradient suggesting a boundary; a coarse representation may suffice | Detect an episode boundary or a salient change in the chosen state features |
| Use the local normalized gradient as a surface-normal proxy for directional shading; near-tangency to the view can indicate a contour | Emphasize an occurrence according to the observer's perspective and the direction of change in a selected narrative relation |
| Classify samples into material contributions and accumulate or composite them under a transfer function | Accumulate evidence of cooperation, betrayal or institutional failure across occurrences; selectively surface that evidence in a report or telling |

These are illustrative uses of a shared ray, not a requirement that
every computation use identical samples or sampling intervals. Opacity
compositing, for example, is generally order-dependent. In narrative
we need not assume a continuous field, scalar gradient, universal
metric or uniform step size. The comparable abstraction is a path
through evidence, a choice of features and scale, and a rule governing
how that evidence is interpreted or accumulated.

The reader's choice cursor is just one such path. An overlay may consume
the same committed steps at a different cadence, traverse a projection
of their relationships, or navigate journal-space rather than choice-space.
These are different traversal domains: replaying or interpreting a
journal is not following an actionable edge in the world again.
A local interaction may advance the reader's cursor without advancing
any episode-scale pattern; a single occurrence may satisfy several
patterns at once. There need not be a separate VM or execution lane
for each observer.

A Propp-function overlay {cite}`propp_morphology_1968`, for example,
might maintain a cursor over a particular morphological pattern. It advances when there is a witness
that the current function has been satisfied (see Theoretical Heritage
and #766), not simply when a block with the corresponding label was
visited. Opening a gate may realize violation of an interdiction if
an earlier order established one, or be an entirely ordinary action
otherwise. Conversely, disclosing a prohibited secret might realize
the same function without involving a gate. A macro-level transition
can therefore be supported by very different micro-level traversals.
The next unsatisfied function describes a new set of dramatic demands:
if the overlay participates in planning, those demands may inform
the offers and dependencies used to recruit concepts and episodes.
They do not authorize fabricating the witness or forcing the reader
through a predetermined sequence of actions.

Similarly, a journal-space observer could assemble a thread of broken
promises across otherwise unrelated scenes, while an institutional
observer tracks administrative compliance over the same interval.
Neither needs to reconstruct every intervening choice in the reader's
interface. A report can then emphasize one pattern without making
claims on behalf of the underlying history that its evidence does
not support. Genre itself may help select which features deserve this
attention.

Distinguish a derived observation from an active planner. A passive
overlay should be recoverable from committed evidence and its declared
interpretation, without mutating the world. An active overlay may
participate in normal planning, provisioning and update; any consequential
choice of binding or progression that is not recoverable from history
must be accounted for in replay. This is a separation of authority, not
a demand for new cursor classes, a separate scheduler, or a new phase bus.

**Evidence / falsifiers.** Start with a bounded committed history and
realize it in two materially different discourses while preserving the
referents and causal facts appropriate to each. For a second witness,
construct a viable dramatic configuration from a small set of constraints,
execute alternative choices through ordinary Ledger transitions, and
assess whether the realized experiences convey the intended tension.
Compare the constructive approach with forward simulation and sifting
using declared costs (authored primitives, simulated steps, rejected
candidates) and human judgment of dramatic fitness; do not presume the
constructive approach always wins. If a telling changes committed facts
without an explicit transition, or a supposedly improvised outcome has
no support in the history, the claimed correspondence fails. For the
multi-scale observer, test the same local action with and without its
required antecedent, and two different actions that satisfy the same
higher-order function. Check that advancing an interpretive journal
cursor does not mutate the world, and that an active overlay affects
future offers only through ordinary planning and provisioning. None of
these proofs requires a new VM, a learned metric, or a general story
sifter.

The objective is not to model every possible thing about a world or its
telling, but to make the correspondence between the representations
explicit enough to exploit, test and revise it.

---

## The Observer Roles

```{storytangl-topic}
:topics: multi_lane
:facets: overview, design
:relation: documents
:related: journal, ledger, traversal
```

Three roles interact with the narrative system, each engaging a different
layer:

| Role | Engages | Primary Actions |
|------|---------|-----------------|
| **Creator** | Fabula | Define story world, write scripts, set up concept templates and dependencies |
| **Navigator** | Episodic process | Make choices, trigger traversals, observe state changes |
| **Presenter** | Syuzhet | Format journal output for a specific medium and audience |

These roles may be filled by humans, algorithms, or AI agents — the engine
doesn't care.  A human author creates the fabula; a human player navigates it;
a web client presents it.  But equally: an LLM could author worlds, a
Monte Carlo tree search could navigate for testing, and a PDF generator
could present for print.

The **multi-lane** extension (planned) allows multiple navigators to traverse
the same fabula simultaneously from different perspectives, producing
interleaved syuzhets that can be cross-referenced.

The important conceptual move is that **navigation is an orthogonal role**.
The navigator is not necessarily the presenter, and is not necessarily the
creator. A human reader may pick choices directly, but so may a scheduler, a
test harness, an AI policy, or a replay driver. Multi-lane stories extend that
same idea rather than introducing a new ontology: several navigators operate on
the same underlying fabula, each with its own visibility, perspective, and
decision policy, while the service/presentation layer remains free to surface
one lane, several lanes, or a stitched cross-reference view.

**Implementation:** Creator → `StoryCompiler` + `WorldBuilder`;
Navigator → `Frame` + `Ledger` (user choices drive `follow_edge`);
Presenter → typed journal fragments + an application/client presentation adapter.

---

## Determinism and Replay

Working thesis 8 states the intent: the same seed and the same choices
reproduce the same story, and another seed with the same choices keeps the
shape, or keeps it up to the point of divergence, depending on where the author
admits chance.  This section says why that matters and what the engine
currently does about it.

It is a **narratological commitment** as much as an implementation choice.  The
syuzhet is a *particular* collapse of the fabula.  To study narrative
structure, you need to be able to reproduce that collapse, branch from a point,
and compare alternative collapses.  Without that, the engine would be a
storytelling tool.  With it, the engine is a **narratological instrument**.

What supports it today:

- **A record per step.**  The ledger keeps a step record and a state delta for
  every traversal hop, and a full checkpoint at the start and periodically
  thereafter.  Rollback restores a checkpoint and applies the deltas after it;
  each delta carries the state hash before and after, so a mismatch is
  detected.
- **Seeded chance.**  Random draws during a step come from a generator seeded
  from the current story state, the cursor and the step, so re-planning the
  same step gives the same result.
- **Ordered dispatch.**  Handlers run in a defined priority order within each
  phase, and receipts record what ran.
- **Recorded realizations.**  The journal stores what was told, so reproducing
  a telling does not depend on re-running whatever produced it.  Generated
  media keeps the request it was made from and the hash of its content.

What it does not yet do:

- Two stories created from the same world do not share identities, so a list
  of choices from one cannot be applied to another by identifier.
- The step record names the edge that was chosen but not any payload that came
  with the choice.
- Nothing re-executes a list of choices and compares the result with the
  recorded one.

**Implementation:** `Ledger` (step records, replay deltas, checkpoints);
`DiffReplayEngine`; the seeded generator on `Frame`; `CallReceipt` on every
dispatch.

---

## Theoretical Heritage

StoryTangl draws on established narratological theory, but treats it as
**engineering specification** rather than literary criticism.  The question
is not "is Genette's taxonomy correct?" but "can we implement it as code,
and does the implementation reveal anything the theory didn't predict?"

Key correspondences:

| Theorist | Concept | Engine Mapping |
|----------|---------|----------------|
| **Bal** {cite}`bal_narratology_2017` | Fabula / Story / Text | Graph / Frame / Journal |
| **Genette** {cite}`genette_narrative_1980` | Order, duration, frequency, focalization | Phase bus operations (planned discourse layer) |
| **Chatman** {cite}`chatman_story_1978` | Kernels vs. satellites | Required vs. optional dependency edges |
| **Barthes** {cite}`barthes_introduction_1975` | Nuclei vs. catalyzers | Planning-phase offers (critical) vs. provisioning backfill (optional) |
| **Propp** {cite}`propp_morphology_1968` | Morphological functions | What an occurrence does in this walk, judged by its antecedents and consequences; a re-entrant subgraph template is one way to produce one |
| **Polti** {cite}`polti_thirty-six_1916` | Dramatic situations | A parameterized episode whose roles are bound to each other (this pursuer threatens this petitioner), offered wherever a viable cast exists |
| **Aarseth** {cite}`aarseth_cybertext_1997` | Scriptons / textons | Journal output / graph + ledger |
| **Short** {cite}`short_beyond_2016,short_storylets_2019` | Storylets + QBN | Offer system with dependency preconditions |

A Propp function is not a subgraph.  Propp defines a function by its
significance for the course of the action, so the same episode can do
different work in different walks: opening a gate violates an interdiction
only in a walk where the order was given.  A subgraph template can be
written to produce a function, but whether a walk realizes it is a question
about that walk's history.  The engine can answer it, and the answer is a
witness, not a tag (#766). See also the discussion of multi-scale
observation in Shape, Appearance, and Narrative Rendering: a function
cursor may advance on such a witness independently of the reader's
choice cursor.

The engine is designed to validate these theories empirically: if Bal's
three layers genuinely capture independent concerns, then modifying the
discourse layer should change how a story *reads* without changing what
*happens*.  If Chatman's kernel/satellite distinction is real, then removing
satellite nodes should leave the story structurally complete.  These are
testable claims, and the engine provides the apparatus to test them.

For implementation-specific follow-up, see the subpackage design notes and the
research-direction summary in the root README.

### Crawford's Erasmatron — research antecedent

Chris Crawford {cite}`crawford_assumptions_1999` argues for **verb-centered**
interactive drama rather than choosing character or plot as its primary atom.
An authored dramatic *sentence* binds a verb to participating actors and
secondary objects; each role carries options for plausible reactions. The
engine automates comparatively mundane behavior, such as movement and gossip,
while artist-specified decision equations guide dramatically significant verb
choices. Crawford's proposed **assisted storytelling** instead lets the user
direct characters by selecting among viable actions.

His example of Lancelot's gossip algorithm telling Arthur about the affair
with Guinevere illustrates how a locally sensible decision can fail against
the larger relationship context. His **complexity-threshold** argument and
reported difficulty getting authors to finish storyworlds are useful warnings
about the gap between correct transitions and believable drama, and about the
cost of authoring behavioral policies.

This is historical prior art for the parked [Project Deikto research issue](https://github.com/derekmerck/storytangl/issues/643):
dramatic situation schemas, role-bound action/reaction affordances, and
navigation/selection policy are separable concerns. It is **not** a claim that
Erasmatron's historical language or autonomous dramatic behavior is already
implemented in StoryTangl.

---

## What This Document Does Not Cover

- **How** the phase pipeline works → see [`engine/src/tangl/vm/VM_DESIGN.md`](../../api/vm/VM_DESIGN.md)
- **How** the graph primitives work → see [`engine/src/tangl/core/CORE_DESIGN.md`](../../api/core/CORE_DESIGN.md)
- **How** story concepts are modeled → see `engine/src/tangl/story/`
- **Where** a narrative distinction should live (prose, structure, or a
  contributed affordance) → see [NARRATIVE_CONTROL.md](NARRATIVE_CONTROL.md)
- **How** the service layer transforms fragments → see `engine/src/tangl/service/`
- **What** research directions follow from this → see the root `README.md`
  and package-level design notes

This document is the **why**.  The subpackage design docs are the **how**.
