"""Throwaway probe: draw Faie figures from the old Afreet masters with StoryTangl's own catalog, plan and forge.

    PYTHONPATH=engine/src python scratch/faie_cities/figure_probe.py <paperdolls/resources> <output dir>

The masters are not in this repository; `worlds/modiste_demo/resources/provenance.json` names the source.
Writes one SVG per figure. Open them in a browser: the 2024 master needs hard-light blending.
"""
import copy, sys
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from lxml import etree
sys.path.insert(0, str(Path(__file__).parents[2] / "worlds/modiste_demo"))
import modiste_demo.domain as D
_parse = D.parse_annotation
# The older master names many layers for the thing, not its channel. That reading belongs to the world.
NAMES = {"wings": "wing", "shirt": "primary", "shorts": "primary", "jumpsuit": "primary", "leggings": "primary", "hood": "primary",
         "hat": "secondary", "lhand": "secondary", "rhand": "secondary", "frame": "trim", "legs": "trim", "buttons": "trim", "lenses": "secondary", "primaary": "primary"}
def parse_annotation(i, ch):
    name, found, hints, other = _parse(i, ch)
    if not found and name in NAMES and not {"shadow", "diffuse"} & set(other): found = (NAMES[name],)
    return name, found, hints, other
D.parse_annotation = parse_annotation; palette_targets = D.palette_targets
from tangl.media.media_creators.svg_forge.svg_catalog import SvgGroupDeclaration, index_svg_catalog
from tangl.media.media_creators.svg_forge.svg_plan import Recipe, resolve_plan
from tangl.media.media_creators.svg_forge.svg_source_manager import SvgSourceManager as S
from tangl.media.media_creators.svg_forge.vector_forge import VectorForge
from tangl.media.media_creators.svg_forge.vector_spec import VectorSpec
from tangl.media.media_resource.resource_manager import ResourceManager
U, OUT = Path(sys.argv[1]), Path(sys.argv[2])
SRC = {"v1": U/"v1/paperdoll_shapes_v1.forge.svg", "v2": U/"paperdoll_shapes.forge.svg"}
G = "{http://www.w3.org/2000/svg}g"
CH = frozenset("skin hair primary secondary trim wing lace bone metal".split())
PAL = {"p": {k: {"fill": v} for k, v in dict(skin="#DEB093", hair="#f2e7c7", primary="#4b6f8f", secondary="#a9c3d6", trim="#e8d9a8", wing="#b9d7e8", lace="#3c5a70", bone="#d9d2bf", metal="#777").items()}}
TINK = {"primary": "#8a3b2a", "secondary": "#c98a5a", "hair": "#9a3300", "wing": "#e0b070", "lace": "#7a3a1a", "trim": "#d9b25a"}
GILL = {"skin": "#6f8f6a", "primary": "#4d5f3a", "secondary": "#8a9a6a", "bone": "#cfc7a8"}
CATCH = {"primary": "#4a4038", "secondary": "#6d5f50", "trim": "#9a8a6a", "hair": "#4f1a00"}
def norm(i): return S.clean_label(i).strip()
def draw(name, ver, picks, over=None):
    src = etree.parse(str(SRC[ver])).getroot(); out = OUT; out.mkdir(parents=True, exist_ok=True)
    sub = etree.Element(src.tag, nsmap=src.nsmap, attrib=dict(src.attrib)); decl = []
    for c in src:
        if isinstance(c.tag, str) and etree.QName(c).localname in ("defs", "style"): sub.append(copy.deepcopy(c))
    for n, top in enumerate(src):
        if top.tag != G: continue
        want = picks.get(norm(top.get("id")).split("0000")[0].strip(), ())
        if not want: continue
        p = etree.SubElement(sub, G, attrib={k: v for k, v in top.attrib.items() if k != "style"}); left = set(want)
        for m, g in enumerate(top):
            if g.tag == G and norm(g.get("id")) in left:
                left.discard(norm(g.get("id"))); p.append(copy.deepcopy(g))
                found = {c for e in g.iter() if e.get("id") for c in parse_annotation(e.get("id"), CH)[1]}
                decl.append(SvgGroupDeclaration(key=f"{n}.{norm(g.get('id'))}", source_id=g.get("id"), order=n*1000+m, channels=tuple(sorted(found))))
        if left: print(name, "NOT FOUND", left)
    for e in sub.iter(G):  # the old forge blended every diffuse layer; the masters do not say so themselves
        if (e.get("id") or "").startswith("diffuse"): e.set("style", "mix-blend-mode:hard-light;" + e.get("style", ""))
    f = out/f"{name}.src.svg"; f.write_bytes(etree.tostring(sub)); rit = ResourceManager(out.resolve()).register_file(f.resolve())
    cat = index_svg_catalog(rit, tuple(decl), channels=CH, palettes=PAL)
    plan = resolve_plan(cat, Recipe(selections=tuple(d.key for d in decl), palette="p", overrides={k: {"fill": v} for k, v in (over or {}).items()}), palettes=PAL)
    if not plan.ok: print(name, "PLAN", [(d.code, d.subject, d.detail) for d in plan.diagnostics][:6]); return
    try: targets = palette_targets(f, plan, CH)
    except ValueError as e: print(name, "TARGETS", e); return
    spec = VectorSpec(source_id=uuid4(), source_hash=rit.get_content_hash(), source_sha256=cat.source_sha256, plan_identity=plan.identity,
        registration=plan.registration, locators=tuple(e.locator for e in plan.entries), bindings=plan.bindings, targets=targets)
    try: svg, _ = VectorForge().create_media(spec, source=f.read_text())
    except ValueError as e: print(name, "FORGE", e); return
    (out/f"{name}.svg").write_text(svg); print(name, "ok", len(plan.entries), "parts", len(svg)//1000, "KB")
B1 = ["bottom", "top", "rarm", "larm", "head"]
draw("winder_up", "v1", {"back": ["wings-dragonfly"], "body": B1, "top": ["jumpsuit"], "head": ["hair-pixie1"]})
draw("winder_hobbled", "v1", {"back": ["wings-dragonfly+down"], "body": B1, "top": ["jumpsuit"], "head": ["hair-pixie1"]})
draw("tinker", "v1", {"back": ["wings-bug"], "body": B1, "bottom": ["pocket_pants"], "top": ["engin_shirt"], "accessory": ["goggles", "engin_gloves"], "head": ["hair-shaved_sides"]}, TINK)
draw("garden", "v1", {"back": ["wings-butterfly"], "body": B1, "top": ["jumpsuit"], "head": ["hair-long1"]}, {"primary": "#5f7f4a", "hair": "#4f1a00", "wing": "#d9c27a"})
draw("catcher", "v1", {"body": B1, "top": ["catcher"], "hat": ["catcher_hood"]}, CATCH)
draw("gilly", "v2", {"back": ["wings-skeletal"], "body": ["bottom", "top", "arms", "head-toad", "hands-toad", "feet-toad"], "bottom": ["jeans"], "top": ["tank", "hoodie"]}, GILL)
draw("winder_v2", "v2", {"back": ["wings-dragonfly"], "body": ["bottom", "top", "arms", "head-base"], "bottom": ["jeans"], "top": ["tank", "jacket"], "head": ["hair-swept"]})
draw("neko", "v1", {"back": ["tail-cat"], "body": ["bottom", "top", "rarm", "larm", "head-cat", "claws"], "top": ["jumpsuit"]}, {"primary": "#3a3550", "skin": "#5a5560"})
