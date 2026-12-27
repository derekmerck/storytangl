# Crossroads Inn: Sponsor First

**Intent:** show Aria offering one owned conversation to ordinary receiving
blocks through an actual shared Role and structural scene requirement. Compare
[Receiver First](../crossroads_receiver/), which authors the calls at each site.
Both use near-native YAML; receiver-first and sponsor-first describe authoring
organization, not different programming languages.

From the repository root, start `poetry run tangl-cli`, then enter:

```text
create_user crossroads-reader
run_script worlds/crossroads_sponsor/cli_witness.txt
```

Or use `create_story crossroads_sponsor` and choose freely. Aria's news unlocks
“Leave with the news.” The hearth and table expose Aria through their scene's
`bard` Role. The yard has no such exposure: its graph has no projected Aria
Action, even though Aria exists in the world. The receiver-first yard retains
an explicit but disabled guarded Action. Once the conversation is consumed,
both inn projections remain attached but unavailable.

## Actual authoring changes

The shipped sponsor-first conversation adds this to the owned Scene; neither
receiver has an Aria call:

```yaml
offer:
  source_requirement: {has_tags: [crossroads_inn]}
  once: true
```

Receiver-first instead puts this call at the hearth, table and yard (the yard's
guard deliberately refuses):

```yaml
- successor: aria.conversation
  return: true
  once: true
  conditions: ["'bard' in roles"]
```

Both worlds declare the same `bard: {actor_ref: aria}` at the inn. The Role is
necessary scope wiring; a catalog Actor alone is not an exposure. Both use the
Scene's `action_name` and the same graph-local news effect.

The maintained extension experiment starts with these shipped files and adds
Bram plus a porch in either order. Its actual patches add the following:

```yaml
# Both versions: actor, shared scene Role, and two navigation links
actors:
  bram:
    name: Bram
    episodes:
      conversation:
        action_name: Ask Bram about the bridge
        blocks:
          message: {content: Bram says the bridge is sound.}
scenes:
  inn:
    roles:
      bram: {actor_ref: bram}
    blocks:
      hearth:
        actions:
          # appended to existing actions
          - {text: Walk to the porch, successor: porch}
      porch:
        content: The porch is sheltered from the rain.
        actions:
          - {text: Return to the hearth, successor: hearth}
```

In sponsor-first, Bram's conversation also gets the same `offer` shape above;
no conversation Actions are added to the existing receivers or porch. In
receiver-first, adding Bram appends the following explicit call at hearth,
table and yard; if the porch already exists it gets the call too. Adding the
porch appends Aria's guarded call and, if Bram already exists, Bram's call:

```yaml
- successor: bram.conversation
  return: true
  once: true
  conditions: ["'bram' in roles"]
```

Thus Bram requires one actor/episode and one shared Role in both versions; the
receiver-first patch additionally has three explicit calls for the baseline
sites, or four if the porch already exists. The porch requires one block and two
navigation links in both; receiver-first adds one or two conversation calls
according to whether Bram has already been added. These are counts for these
actual patches, including the out-of-scope control, not a general complexity
formula. Both construction orders are executed and compared semantically.

## Optional extension: Aria is busy

The maintained Service test also applies this recipe to the shipped data. Merge
the following fields into the existing declarations and append the action to
the hearth's existing actions:

```yaml
globals:
  aria_ready: false
actors:
  aria:
    episodes:
      conversation:
        offer:
          availability:
            - {expr: aria_ready}
scenes:
  inn:
    blocks:
      hearth:
        actions:
          - text: Wait for Aria
            successor: hearth
            effects:
              - "graph.locals['aria_ready'] = True"
```

Her conversation remains attached but unavailable until the player waits.
Waiting makes the same Action available; the conversation returns to the hearth
and its normal once rule then makes the offer unavailable again.

## Maintained evidence and limits

The shipped bundles are loaded by normal discovery and Service creation. The
[Service/JSON tests](../../engine/tests/loaders/test_crossroads_authoring.py)
use emitted choice IDs, exercise both actual callers, shared consumption,
outside scope, JSON restoration and extension orders. The [CLI tests](../../apps/cli/tests/test_world_cli_witnesses.py)
run both world-owned scripts through the cmd2 CLI and surface command errors.
These are local Service and CLI witnesses for [#438](https://github.com/derekmerck/storytangl/issues/438),
not evidence of REST, media, visual parity or universal conformance.

The supported projection is EAGER and mutable. LAZY/JIT and frozen projection,
richer invocation context, Fire Aria and return policy remain follow-ups under
[#702](https://github.com/derekmerck/storytangl/issues/702) and
[#255](https://github.com/derekmerck/storytangl/issues/255).


### Bounded pull/push comparison

The [Crossroads comparison test](../../engine/tests/loaders/test_crossroads_authoring.py)
starts a fresh story for each prefix and traverses every available choice through
Service up to three reader choices. It compares 25 prefixes, including the
initial state, repeat visits, and arrival at the authored ending. Each pair is
compared by its authored beat, available choice labels, rumor count, latest
journal text, number of open calls, and continuation status. Choices beyond the
bound remain visible in the last observation. An unmatched beat or an unexpected
empty frontier is reported as unknown.

The two shipped versions agree on these observations. The receiver's disabled
outside call and the sponsor's absent call are equivalent under the *available
choice* observation. This comparison does not extend to how the two menus
disclose unavailable actions or to arbitrary story lengths.

The negative control edits a temporary copy of Sponsor First. At the table,
leaving with the news requires two rumors instead of one. The first divergence
is **Ask Aria about the northern road → Walk to the table**. Receiver First
offers **Leave with the news**, and the modified Sponsor First does not. The
other compared fields agree. Both versions use declarative YAML, so this is a
bounded comparison of receiver- and sponsor-authored relationships for
[#692](https://github.com/derekmerck/storytangl/issues/692).
