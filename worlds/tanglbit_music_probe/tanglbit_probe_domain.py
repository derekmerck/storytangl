"""The Crossroads media probe's public knowledge readout."""

from tangl.core import BehaviorRegistry
from tangl.presentation.projection import (
    InfoAffordance,
    KvListValue,
    ProjectedSection,
    ProjectionRequest,
)
from tangl.presentation.values import KvRow
from tangl.vm.runtime.frame import PhaseCtx

CHANNEL = "ui-knowledge"
world_dispatch = BehaviorRegistry(label="tanglbit_probe.presentation")


def advertise_knowledge(**_kw: object) -> InfoAffordance:
    return InfoAffordance(channel_id=CHANNEL, label="What you know")


def project_knowledge(
    *, ctx: PhaseCtx, request: ProjectionRequest, **_kw: object,
) -> ProjectedSection | None:
    if CHANNEL not in request.requested_channels():
        return None
    road_status = "Open" if ctx.graph.locals["northern_road_known"] else "Unknown"
    return ProjectedSection(
        section_id="knowledge",
        title="What you know",
        value=KvListValue(items=[KvRow(key="Northern road", value=road_status)]),
    )


world_dispatch.register(advertise_knowledge, task="advertise_story_info_channels")
world_dispatch.register(project_knowledge, task="get_story_info")


def get_authorities() -> list[BehaviorRegistry]:
    return [world_dispatch]
