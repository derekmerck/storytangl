"""World-owned catalog, finite applicant slots and explicit UPDATE completion."""
from __future__ import annotations

from pathlib import Path
from typing import cast

from pydantic import Field
import yaml

from tangl.core import BehaviorRegistry, TokenCatalog
from tangl.mechanics.demographics import (
    GenerationReceipt, GenerationRequest, HasDemographics, NameBank, Origin,
    complete_generation, name_catalog,
)
from tangl.prose.naming import (
    PersonalNamedActor, ProseBlock, get_authorities as naming_authorities,
)
from tangl.vm.runtime.frame import PhaseCtx


# Loading this world adopts its own authored banks and nothing else: no national
# pack is registered. Each resource file holds one authored NameBank.
BANK_DIR = Path(__file__).resolve().parents[1] / "resources" / "names"
NAMES = name_catalog(overrides=tuple(
    NameBank.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    for path in sorted(BANK_DIR.glob("*.yaml"))
))


def get_token_catalogs(**_kwargs: object) -> list[TokenCatalog[NameBank]]:
    """Publish this world's explicit offers through the ordinary module seam."""
    return [NAMES]


class Applicant(PersonalNamedActor, HasDemographics):
    """One template-materialized cast slot with the existing name/profile owners."""

    generation_request: GenerationRequest = Field(
        json_schema_extra={"unstructurable": True},
    )
    generation_receipt: GenerationReceipt | None = Field(
        default=None, json_schema_extra={"include": True, "unstructurable": True},
    )
    rename_receipt: GenerationReceipt | None = Field(
        default=None, json_schema_extra={"include": True, "unstructurable": True},
    )

    def latin_request(self) -> GenerationRequest:
        request = self.generation_request
        assert request.origin is not None
        return request.model_copy(update={
            "origin": Origin(label=request.origin.label, banks={"lat": 1}),
        })


class CompleteApplicant(ProseBlock):
    """An explicit UPDATE entry for one scene-bound applicant."""


class RenameApplicant(ProseBlock):
    """An explicit UPDATE entry for replacing a completed name."""


desk_dispatch = BehaviorRegistry(label="casting_desk.update")


@desk_dispatch.register(task="apply_update", wants_caller_kind=CompleteApplicant)
def complete_applicant(*, caller: CompleteApplicant, ctx: PhaseCtx, **_kwargs: object) -> None:
    applicant = cast(Applicant, ctx.get_ns()["applicant"])
    if applicant.generation_receipt is not None:
        return
    request = applicant.generation_request
    if ctx.graph.locals.get("latin_palette") and request.origin and "salon" in request.origin.banks:
        request = applicant.latin_request()
    (
        applicant.personal_name, applicant.demographic, applicant.generation_receipt,
    ) = complete_generation(
        request, personal_name=applicant.personal_name,
        demographic=applicant.demographic, receipt=applicant.generation_receipt, ctx=ctx,
    )


@desk_dispatch.register(task="apply_update", wants_caller_kind=RenameApplicant)
def rename_applicant(*, caller: RenameApplicant, ctx: PhaseCtx, **_kwargs: object) -> None:
    applicant = cast(Applicant, ctx.get_ns()["applicant"])
    if applicant.rename_receipt is not None:
        return
    request = applicant.latin_request().model_copy(update={"facts": set()})
    original = applicant.personal_name
    assert original is not None
    blank_name = original.evolve(given_name=None, family_name=None)
    applicant.personal_name, _, applicant.rename_receipt = complete_generation(
        request, personal_name=blank_name, demographic=applicant.demographic,
        receipt=None, ctx=ctx,
    )


def get_authorities() -> list[BehaviorRegistry]:
    return [*naming_authorities(), desk_dispatch]
