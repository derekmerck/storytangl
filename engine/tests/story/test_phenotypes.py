"""Phenotypes prime an instance: caller over phenotype over template over class."""
from collections import Counter
from enum import Enum
from random import Random
from uuid import UUID, uuid5

import pytest
import yaml
from pydantic import Field

from tangl.core import EntityTemplate, Selector, TemplateRegistry
from tangl.mechanics.games.rps_game import RpslsMove
from tangl.mechanics.presence.look import HasSimpleLook, Look
from tangl.mechanics.progression.measures import Quality
from tangl.story import Actor, InitMode, StoryCompiler, World
from tangl.utils.enum_plus import EnumPlusMixin
from tangl.utils.reduce_default import reduce_default


class Skill(EnumPlusMixin, Enum):
    CRAFT = "craft"
    FIGHT = "fight"


class FaieLook(Look):
    outfit_palette: str | None = None
    body_type: str | None = None


class PhenoFaie(HasSimpleLook, Actor):
    demographic_origin: str = "sprite"
    background: str | None = None
    affiliation: RpslsMove | None = None
    mind: Quality = Quality.MID
    body: Quality = Quality.MID
    wing_qual: Quality = Quality.MID
    age: int = 0
    purse: dict[str, int] = Field(default_factory=dict)
    skills: list[Skill] = Field(default_factory=list)
    look: FaieLook = Field(
        default_factory=FaieLook, json_schema_extra={"include": True, "unstructurable": True},
    )


FAIE = yaml.safe_load("""
garden_faie:
  affiliation: rock
  background: [flower-painter, mushroom-minder]
  look: {hair_color: brunette, outfit_palette: green}
corsair_faie:
  affiliation: paper
  background: [breeze, flitter, hairruffler]
  skills: [craft]
  wing_qual: good
  look: {hair_color: blonde, outfit_palette: blue}
tinker_faie:
  affiliation: scissors
  background: [spark, smudge, blaze, crackle]
  skills: [craft]
  look: {hair_color: red, outfit_palette: red}
bufo_faie:
  affiliation: lizard
  background: [splash, gillykin, pondskipper]
  look: {body_type: toad, skin_tone: other, outfit_palette: damp}
neko_faie:
  affiliation: spock
  look: {body_type: feline, outfit_palette: dark}
damaged_faie:
  background: [unknown]
  affiliation: {rock: 10, paper: 5, scissors: 3, lizard: 1, spock: 1}
  mind: poor
  body: poor
  wing_qual: poor
""")


def faie_template(payload=None, **kwargs) -> EntityTemplate:
    return EntityTemplate(payload=PhenoFaie(label="faie", **(payload or {})),
                          **{"phenotypes": FAIE, **kwargs})


def born(number: int) -> UUID:
    return uuid5(UUID(int=7), str(number))


def test_drawing_rules() -> None:
    rng = Random(0)
    assert {reduce_default([2, 5], rng) for _ in range(100)} == {2, 3, 4, 5}
    assert {reduce_default(["a", "b", "c"], rng) for _ in range(100)} == {"a", "b", "c"}
    assert {reduce_default([True, False], rng) for _ in range(100)} == {True, False}
    assert reduce_default(["only"], rng) == "only"
    drawn = Counter(reduce_default({"this": 10, "that": 2, "never": 0}, rng) for _ in range(600))
    assert drawn["this"] > 3 * drawn["that"] > 0 and not drawn["never"]


def test_caller_over_phenotype_over_class() -> None:
    betty = faie_template().materialize(phenotype="tinker_faie", uid=born(1), name="Betty")
    assert betty.name == "Betty"  # the caller
    assert betty.skills == [Skill.CRAFT] and betty.affiliation is RpslsMove.SCISSORS
    assert betty.background in FAIE["tinker_faie"]["background"]
    assert betty.demographic_origin == "sprite" and betty.mind is Quality.MID  # the class
    assert faie_template().materialize(phenotype="tinker_faie", skills=["fight"]).skills == [Skill.FIGHT]


def test_phenotype_over_template_and_nested_fields_merge() -> None:
    template = faie_template({"wing_qual": "poor", "age": 9, "look": FaieLook(eye_color="green")})
    flier = template.materialize(phenotype="corsair_faie", look={"outfit_palette": "black"})
    assert flier.wing_qual is Quality.GOOD and flier.age == 9
    look = flier.look
    assert (look.eye_color.value, look.hair_color.value, look.outfit_palette) == (
        "green", "blonde", "black")
    assert template.materialize().wing_qual is Quality.POOR  # no phenotype asked for


def test_the_field_type_says_what_is_a_distribution() -> None:
    template = faie_template(phenotypes={"odd": {
        "skills": ["craft", "fight"], "purse": {"coin": 5}, "age": [2, 5], "background": ["a", "b"],
    }, "varied": {"skills": [["craft"], ["craft", "fight"]]}})
    odd = template.materialize(phenotype="odd")
    assert odd.skills == [Skill.CRAFT, Skill.FIGHT] and odd.purse == {"coin": 5}
    assert 2 <= odd.age <= 5 and odd.background in ("a", "b")
    assert {len(template.materialize(phenotype="varied", uid=born(n)).skills)
            for n in range(20)} == {1, 2}


def test_an_instance_repeats_and_fields_draw_apart() -> None:
    def backgrounds(phenotype) -> list[str]:
        template = faie_template(phenotypes={"it": phenotype})
        return [template.materialize(phenotype="it", uid=born(n)).background for n in range(20)]

    plain = {"background": ["a", "b", "c"]}
    assert len(set(backgrounds(plain))) == 3
    assert backgrounds(plain) == backgrounds(plain) == backgrounds({"age": [1, 90], **plain})

    template = faie_template()
    one, again = (template.materialize(phenotype="garden_faie", uid=born(1)) for _ in "ab")
    assert one.value_hash() == again.value_hash()  # the owned look's id included


def test_a_template_can_name_its_population() -> None:
    template = faie_template(phenotype={"garden_faie": 10, "corsair_faie": 5})
    crowd = Counter(template.materialize(uid=born(n)).affiliation for n in range(300))
    assert crowd.keys() == {RpslsMove.ROCK, RpslsMove.PAPER}
    assert crowd[RpslsMove.ROCK] > crowd[RpslsMove.PAPER]
    assert template.materialize(phenotype="neko_faie").affiliation is RpslsMove.SPOCK


def test_primed_values_are_kept_not_drawn_again() -> None:
    her = faie_template().materialize(phenotype="damaged_faie", uid=born(3))
    back = PhenoFaie.structure(her.unstructure())
    assert back.value_hash() == her.value_hash()


@pytest.mark.parametrize(("phenotypes", "message"), [
    ({"bad": {"wings": "good"}}, "no field 'wings'"),
    ({"bad": {"look": {"outfit_pal": "damp"}}}, r"look\.outfit_pal"),
    ({"bad": {"mind": {"good": 99, "pooor": 1}}}, "mind"),  # a rare option is still tried
    ({"bad": {"background": {"a": "lots"}}}, "'bad'"),
    ({"bad": {"background": []}}, "'bad'"),
])
def test_mistakes_fail_when_declared(phenotypes, message) -> None:
    with pytest.raises(ValueError, match=message):
        faie_template(phenotypes=phenotypes)


def test_a_mix_that_cannot_be_drawn_fails_when_declared() -> None:
    with pytest.raises(ValueError, match="greater than zero"):
        faie_template(phenotype={"garden_faie": 0, "tinker_faie": 0})


def test_the_order_weights_are_written_in_does_not_matter() -> None:
    mix = {"a": 1, "b": 2, "c": 3}
    turned = dict(reversed(mix.items()))
    assert all(reduce_default(mix, Random(n)) == reduce_default(turned, Random(n)) for n in range(20))


def test_unknown_phenotype_is_refused() -> None:
    with pytest.raises(ValueError, match="no phenotype"):
        faie_template(phenotype="tinkr_faie")
    with pytest.raises(ValueError, match="no phenotype"):
        faie_template().materialize(phenotype="tinkr_faie")


def script() -> dict:
    return {
        "label": "mews",
        "actors": {"faie": {"kind": PhenoFaie, "phenotypes": FAIE, "phenotype": "tinker_faie"}},
        "scenes": {"mews": {"blocks": {"start": {"content": "Cages."}}}},
    }


def test_authored_phenotypes_compile_materialize_and_decompile() -> None:
    compiler = StoryCompiler()
    bundle = compiler.compile(script())
    assert not bundle.issues
    template = bundle.template_registry.find_one(Selector(label="faie"))
    assert template.phenotypes == FAIE
    source = compiler.decompile(bundle)
    assert source["actors"]["faie"]["phenotypes"] == FAIE
    assert source["actors"]["faie"]["phenotype"] == "tinker_faie"

    world = World.from_script_data(script_data=script())
    graph = world.create_story("story", init_mode=InitMode.EAGER).graph
    faie = graph.find_one(Selector(has_kind=PhenoFaie))
    assert faie.skills == [Skill.CRAFT] and faie.look.hair_color.value == "red"


def test_phenotypes_are_part_of_a_template_and_persist() -> None:
    plain, primed = faie_template(phenotypes={}), faie_template()
    assert plain.content_hash() != primed.content_hash()
    assert EntityTemplate.structure(primed.unstructure()).phenotypes == FAIE
