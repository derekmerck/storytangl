# Peer worlds

A **peer** is a story that lives in its own repository and uses StoryTangl as a dependency. Cedar City and
the Car Wars gamebooks came first. This page is what peers should have in common, so that anyone who knows
one can find their way around the others.

**When a world should be a peer.** `worlds/` in StoryTangl is a teaching collection. Move a world out when
its subject, size, art or rights would get in the way of teaching, or when it needs its own pace. A design
brief may stay in `docs/src/world-designs/`.

## Every peer has

1. **A README** that says what the story is, whether it can be played today, and how to run it.
2. **An `AGENTS.md`** with only this project's rules. It links to StoryTangl's for style and engine
   conventions, and does not copy them.
3. **One pin.** `pyproject.toml` names a StoryTangl commit from `main`, and `poetry.lock` is committed. The
   pin is written nowhere else. Moving it is its own commit, which says why.
4. **A `settings.toml`** at the root with `dynaconf_merge = true`, the world path, and writable cache paths.
   Without the cache path the engine may fail to import outside its container.
5. **Tests that play through the Service, and an honest account of what they need.** If the art is part of
   the game, test it. See *Art and platforms*.
6. **Two checks in CI:** pull requests against the pin, and a weekly run against StoryTangl's `main`. A
   weekly failure means upstream has moved, not that the peer is broken.
7. **Provenance for art.** Committed media has a record of where it came from. Art that cannot be shared is
   not committed to a public repository.

## The boundary

- A peer never patches or works around the engine. It reports the smallest failing example, and the fix
  lands in StoryTangl with its own test.
- A peer does not import from StoryTangl's `worlds/`. That code is not in the installed package.
- StoryTangl does not depend on a peer, and its tests never need one.

## Promoting work upstream

A peer is often where the engine's next feature is worked out. **One peer is enough** when it has settled the
shape of something StoryTangl should make easy. The question is whether the pattern is clear and belongs in
the engine, not how many worlds use it yet.

The usual order: work it out in the peer, move the general part into StoryTangl with its own tests, then
refit the peer and any teaching worlds that benefit. The pygame client's staging went this way: worked out
for Cedar City, promoted, then adopted by existing worlds with staged art.

## Art and platforms

StoryTangl runs in many places, so its tests may not assume that Git LFS has fetched anything. An image
whose bytes a test needs is committed as an ordinary git file, with the reason written beside it. (See
*Media & Binary Assets* in its `AGENTS.md`.)

A peer may choose otherwise: keep everything in LFS, support one platform, need a GPU. If it does:

- its README says so, near the top;
- its CI installs and fetches what it needs, so a missing asset fails clearly;
- it does not expect StoryTangl to chase problems that come from that choice.

## Borrowing between peers

Go ahead. A peer is ordinary Python and ordinary files, so another world can import its story classes, load
its name bank, or draw with its art. Nobody promises that this is easy, and nobody should spend time making
it foolproof.

- **The author owes nothing.** There is no export step, public interface or compatibility promise. An author
  who wants to make borrowing easier may, but it is a kindness and not a requirement.
- **The borrower takes the risk:** pin a commit, expect to read the code, and fix what breaks.
- **Copying is fine** when it is simpler and the license allows it. Say where it came from.

One thing to know first: a save can depend on what was borrowed, so removing or moving it may stop old
saves from opening.

If the same awkward step keeps coming up, that step may belong in StoryTangl. Until then, leave it alone.

## Layout

For a new peer:

```text
README.md  AGENTS.md  pyproject.toml  poetry.lock  settings.toml
worlds/<world_id>/     world.yaml, scripts, and the world's domain module
tests/                 plays each world through the Service
.github/workflows/     ci.yml
```

Existing peers need not move. Everything else is up to the project: a codec, a design document, a writing
guide, build scripts, whether it is an installable package.

## Before going public

Add a license, and check that the art, names and source text are yours to publish. MIT, like StoryTangl, is
the default when they are. When they are not, the repository stays private and has no license file until the
rights holder agrees.
