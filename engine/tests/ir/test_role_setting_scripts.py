"""Tests for role and setting script reference semantics."""

from tangl.ir.story_ir.actor_script_models import RoleScript
from tangl.ir.story_ir.location_script_models import SettingScript
from tangl.ir.story_ir.scene_script_models import SceneScript


def test_role_script_accepts_template_reference_and_criteria() -> None:
    role = RoleScript(
        label="guardian",
        actor_template_ref="guard_template",
        actor_criteria={"has_tags": ["veteran"]},
        requirement_policy="CREATE",
    )

    assert role.actor_template_ref == "guard_template"
    assert role.actor_criteria == {"has_tags": ["veteran"]}
    assert role.requirement_policy == "CREATE"


def test_setting_script_accepts_template_reference_and_criteria() -> None:
    setting = SettingScript(
        label="courtyard",
        location_template_ref="courtyard_template",
        location_criteria={"has_tags": ["outdoor"]},
        requirement_policy="EXISTING",
    )

    assert setting.location_template_ref == "courtyard_template"
    assert setting.location_criteria == {"has_tags": ["outdoor"]}


def test_criteria_alone_name_a_provider_so_no_reference_is_inferred() -> None:
    scene = SceneScript.model_validate(
        {
            "label": "committee",
            "blocks": {"session": {"content": "..."}},
            "roles": {"proxy": {"actor_criteria": {"has_tags": ["proxy"]}}},
            "settings": {"hall": {"location_criteria": {"has_tags": ["hall"]}}},
        }
    )

    assert scene.roles["proxy"].actor_ref is None
    assert scene.settings["hall"].location_ref is None
