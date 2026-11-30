"""Authored action declarations keep their tags, so ``ui:`` tags can reach choices."""
import pytest
from pydantic import ValidationError

from tangl.story.fabula.materializer import action_template_from_spec


def test_an_authored_action_keeps_its_tags():
    template = action_template_from_spec(
        {"text": "Close up", "successor": "closeup", "tags": ["ui:plate:world:angola", "internal"]})
    assert template.payload.tags == {"ui:plate:world:angola", "internal"}


def test_an_untagged_action_has_no_tags():
    assert action_template_from_spec({"text": "Go", "successor": "next"}).payload.tags == set()


def test_a_scalar_tag_is_refused_rather_than_split_into_characters():
    with pytest.raises(ValidationError):
        action_template_from_spec({"text": "Go", "successor": "next", "tags": "ui:plate:world:angola"})
