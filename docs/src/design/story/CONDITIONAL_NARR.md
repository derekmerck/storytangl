> **⚠️ Stale document.** This is a YAML-example quickstart that predates the
> current `RuntimeOp`/`Predicate`/`Effect` system. See `CORE_DESIGN.md`
> (RuntimeOp section) and `VM_DESIGN.md` (Traversal Traits) for the current
> architecture.

# Conditional Narratives in StoryTangl

## State Variables

Define global state in your script:

```yaml
globals:
  has_key: false
  player_health: 100
```

## Effects

Modify state when blocks are entered. Write a global through its owner:

```yaml
effects:
  - "graph.locals['has_key'] = True"
  - "graph.locals['player_health'] -= 10"
```

A bare `has_key = True` would only create a node-local shadow, so the
compiler reports it as `compile:shadowed_symbol`. The same applies to a scene
or block that redeclares an outer name in its own `locals`.

Usage rule: the check covers the `locals` and `pre_effects`/`effects`/
`post_effects` of statically authored scenes and blocks. Edge effects (they run
in the arrival node's scope), templates and runtime-created nodes are not
checked; the rule still applies to them.

## Conditions

Gate actions based on state:

```yaml
actions:
  - text: "Use the key"
    conditions:
      - "has_key"
  
  - text: "Break down the door"
    conditions:
      - "player_health > 50"
```

## Items and Flags

```yaml
items:
  sword:
    name: "Iron Sword"

effects:
  - "acquire_item('sword')"

conditions:
  - "has_item('sword')"
```
