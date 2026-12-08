#!/usr/bin/env python3
"""Build Nareun Shake effects and the Character Pop text title.

The documents are based on Apple's shipping Final Cut Pro effects instead of a
single user template.  Native project-loop markers are retained so continuous
animation keeps its original speed and repeats with the host clip.  Only safe,
bounded controls are published.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import os
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from xml.etree import ElementTree as ET


def installed_app_content(names: tuple[str, ...], suffix: str) -> Path:
    candidates = [Path("/Applications") / name / "Contents" / suffix for name in names]
    return next((path for path in candidates if path.exists()), candidates[0])


FCP_EFFECTS = installed_app_content(
    ("Final Cut Pro Creator Studio.app", "Final Cut Pro.app"),
    "PlugIns/MediaProviders/MotionEffect.fxp/Contents/Resources/"
    "PETemplates.localized/Effects.localized",
)

MOTION_LIBRARY = installed_app_content(
    ("Motion Creator Studio.app", "Motion.app"), "LibraryContent"
)
MOTION_FILTERS = MOTION_LIBRARY / "Filters.localized/Distortion.localized"

MOTION_TIME_FILTERS = MOTION_LIBRARY / "Filters.localized/Time.localized"

MOTION_BLUR_FILTERS = MOTION_LIBRARY / "Filters.localized/Blur.localized"

BASES = {
    "wave": FCP_EFFECTS / "Distortion.localized/Wave.localized/Wave.moef",
    "underwater": FCP_EFFECTS / "Distortion.localized/Underwater.localized/Underwater.moef",
    "earthquake": FCP_EFFECTS / "Distortion.localized/Earthquake.localized/Earthquake.moef",
    "bad_tv": FCP_EFFECTS / "Stylize.localized/Bad TV.localized/Bad TV.moef",
}

FCP_TITLES = FCP_EFFECTS.parent / "Titles.localized"
TITLE_BASES = {
    "character_pop": FCP_TITLES / "Build In:Out.localized/Energetic.localized/Energetic.moti",
}

FILTER_PRESETS = {
    "wave": MOTION_FILTERS / "Wave.mopr",
    "ripple": MOTION_FILTERS / "Ripple.mopr",
    "strobe": MOTION_TIME_FILTERS / "Strobe.mopr",
    "echo": MOTION_TIME_FILTERS / "Echo.mopr",
    "prism": MOTION_BLUR_FILTERS / "Prism.mopr",
    "directional_blur": MOTION_BLUR_FILTERS / "Directional Blur.mopr",
}

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "Nareun Shake.localized"
TITLE_OUTPUT = ROOT / "Nareun Text.localized"
INSTALLER = Path(__file__).resolve().parent / "install.command"
ARCHIVE = Path(__file__).resolve().parent / "Nareun_Shake_Install.zip"
POSTINSTALL = Path(__file__).resolve().parent / "pkg/postinstall"
PACKAGE = Path(__file__).resolve().parent / "Nareun_Shake_Install.pkg"
PACKAGE_VERSION = "2.0.1"
STROBE_PLUGIN_UUID = "618700C0-DCCC-42C1-BAC9-0BC9DA5B70F9"

UUID = {
    "image": "66fc0d6af6a911d6a7a7000393670732",
    "rig": "402246385249454b90e08b2ee1b6bf06",
    "widget": "e35c74f01d5042f6b468eb530169bfb7",
    "channel": "fdc1944b229111d7b1c300039389b702",
    "rig_behavior": "dd0036f96c9e4bfdadb82f71fbf5c9d8",
    "filter": "deca4859b16011d7a12d0003936f6f92",
    "rate": "742cb47d503411d891e9000a95b0025a",
    "wriggle": "bf8eeadc172111d891f6000a95b0025a",
    "oscillate": "1a262447ab7011d7bb4600039366fb58",
    "overshoot": "7fff3ca035ca4a4cbb38c70b0103158f",
}

FACTORY_DESCRIPTION = {
    UUID["rig"]: "Rig",
    UUID["widget"]: "Widget",
    UUID["channel"]: "Channel",
    UUID["rig_behavior"]: "Rig Behavior",
    UUID["filter"]: "ProPlugin Filter",
    UUID["rate"]: "Rate",
    UUID["wriggle"]: "Wriggle",
    UUID["oscillate"]: "Oscillate",
    UUID["overshoot"]: "Overshoot",
}

CHECKBOX_FLAGS = "12884901904"

LONG_TIMING = {
    "in": "0 7680000 1 0",
    "out": "2303997696 7680000 1 0",  # Apple's Underwater span: ~5 minutes.
    "offset": "0 7680000 1 0",
}
def parse_document(path: Path) -> ET.Element:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"<\?xml[^>]*>\s*", "", text, count=1)
    text = re.sub(r"<!DOCTYPE[^>]*>\s*", "", text, count=1)
    return ET.fromstring(text)


def factory_map(root: ET.Element) -> dict[str, int]:
    return {node.get("uuid", ""): int(node.get("id", "0")) for node in root.findall("factory")}


def ensure_factory(root: ET.Element, uuid: str) -> int:
    factories = factory_map(root)
    if uuid in factories:
        return factories[uuid]
    new_id = max((int(node.get("id", "0")) for node in root.findall("factory")), default=0) + 1
    factory = ET.Element("factory", {"id": str(new_id), "uuid": uuid})
    ET.SubElement(factory, "description").text = FACTORY_DESCRIPTION[uuid]
    ET.SubElement(factory, "manufacturer").text = "Apple"
    ET.SubElement(factory, "version").text = "1"
    template_index = list(root).index(root.find("template"))
    root.insert(template_index, factory)
    return new_id


def scene(root: ET.Element) -> ET.Element:
    return root.find("scene")


def effect_source(root: ET.Element) -> ET.Element:
    for node in root.iter("scenenode"):
        if node.get("name") == "Effect Source":
            return node
    raise RuntimeError("Effect Source was not found")


def group_layer(root: ET.Element) -> ET.Element:
    layer = scene(root).find("layer")
    if layer is None:
        raise RuntimeError("Group layer was not found")
    return layer


def set_timing(node: ET.Element, values: dict[str, str]) -> None:
    timing = node.find("timing")
    if timing is None:
        timing = ET.Element("timing")
        node.insert(0, timing)
    timing.attrib.clear()
    timing.attrib.update(values)


def clear_publish(root: ET.Element) -> ET.Element:
    settings = scene(root).find("publishSettings")
    for child in list(settings):
        if child.tag != "version":
            settings.remove(child)
    return settings


def publish(settings: ET.Element, object_id: int | str, channel: str, name: str) -> None:
    ET.SubElement(settings, "target", {"object": str(object_id), "channel": channel, "name": name})


def clear_rigs(root: ET.Element) -> None:
    sc = scene(root)
    for child in list(sc):
        if child.tag == "scenenode" and child.get("name") == "Rig":
            sc.remove(child)


def clear_effect_nodes(source: ET.Element) -> None:
    for child in list(source):
        if child.tag in {"filter", "behavior"}:
            source.remove(child)


def source_timing(root: ET.Element) -> dict[str, str]:
    return dict(effect_source(root).find("timing").attrib)


def add_parameter(parent: ET.Element, name: str, param_id: int, flags: str,
                  default: str | float | int, value: str | float | int) -> ET.Element:
    return ET.SubElement(parent, "parameter", {
        "name": name,
        "id": str(param_id),
        "flags": flags,
        "default": str(default),
        "value": str(value),
    })


def add_common_filter_parameters(node: ET.Element, flags: str = "12884901888") -> None:
    add_parameter(node, "Mix", 10001, flags, 1, 1)
    add_parameter(node, "Flip", 10002, "12889161760", 0, 0)
    add_parameter(node, "Input Points", 10003, "12889161760", 1, 1)


def preset_filter(name: str) -> ET.Element:
    """Clone the real filter node shipped with Motion.

    FxPlug parameter layouts are not safely guessable.  Starting with the
    installed preset preserves the plug-in name, version, compound controls,
    and flags used by Motion itself.
    """
    preset = parse_document(FILTER_PRESETS[name])
    node = next(preset.iter("filter"), None)
    if node is None:
        raise RuntimeError(f"{name}: filter preset node was not found")
    return deepcopy(node)


def clone_filter_from_document(root: ET.Element, source: ET.Element,
                               document: Path, plugin_uuid: str,
                               node_id: int, name: str) -> ET.Element:
    """Clone a complete Apple filter node, including its native parameter schema."""
    reference = parse_document(document)
    original = next(
        (node for node in reference.iter("filter") if node.get("pluginUUID") == plugin_uuid),
        None,
    )
    if original is None:
        raise RuntimeError(f"{document.name}: filter {plugin_uuid} was not found")
    node = deepcopy(original)
    node.set("name", name)
    node.set("id", str(node_id))
    node.set("factoryID", str(ensure_factory(root, UUID["filter"])))
    set_timing(node, source_timing(root))
    node.find("baseFlags").text = "8589934608"
    source.append(node)
    return node


def set_scalar_parameter(node: ET.Element, parameter_id: int, value: float | int,
                         *, default: float | int | None = None) -> ET.Element:
    parameter = node.find(f"parameter[@id='{parameter_id}']")
    if parameter is None:
        raise RuntimeError(f"{node.get('name')}: parameter {parameter_id} was not found")
    for child in list(parameter):
        parameter.remove(child)
    parameter.set("value", str(value))
    if default is not None:
        parameter.set("default", str(default))
    return parameter


def add_underwater_filter(root: ET.Element, source: ET.Element, node_id: int,
                          name: str, *, size: float, speed: float,
                          refraction: float) -> ET.Element:
    node = clone_filter_from_document(
        root, source, BASES["underwater"],
        "9FA1F483-1E09-4DD0-870F-C32777D7F1B0",
        node_id, name,
    )
    set_scalar_parameter(node, 1, size, default=2)
    set_scalar_parameter(node, 2, speed, default=0.5)
    set_scalar_parameter(node, 3, refraction, default=100)
    set_scalar_parameter(node, 10001, 1, default=1)
    return node


def add_bad_tv_filter(root: ET.Element, source: ET.Element, node_id: int,
                      name: str) -> ET.Element:
    node = clone_filter_from_document(
        root, source, BASES["bad_tv"],
        "32AB5EE1-BACB-4B81-B44E-6D1E643C8D00", node_id, name,
    )
    values = {
        1: 18,     # horizontal sync waviness
        2: 0,      # animated roll phase
        3: 0,      # no full-frame static
        4: 0.2,    # restrained colour misregistration
        5: 0,
        6: 0,
        7: 3,
        8: 6,
        10001: 1,
    }
    for parameter_id, value in values.items():
        set_scalar_parameter(node, parameter_id, value)
    return node


def add_directional_blur_filter(root: ET.Element, source: ET.Element,
                                node_id: int, name: str,
                                amount: float = 0, angle: float = 0) -> ET.Element:
    node = preset_filter("directional_blur")
    node.set("name", name)
    node.set("id", str(node_id))
    node.set("factoryID", str(ensure_factory(root, UUID["filter"])))
    set_timing(node, source_timing(root))
    node.find("baseFlags").text = "8589934608"
    for parameter in list(node.findall("parameter")):
        node.remove(parameter)
    add_parameter(node, "Amount", 1, "8606711824", 7, amount)
    add_parameter(node, "Angle", 2, "8606711824", 0, angle)
    add_parameter(node, "Crop", 3, "8606711808", 0, 0)
    add_common_filter_parameters(node)
    source.append(node)
    return node


def add_prism_filter(root: ET.Element, source: ET.Element, node_id: int,
                     name: str, amount: float = 4, angle: float = 0) -> ET.Element:
    node = preset_filter("prism")
    node.set("name", name)
    node.set("id", str(node_id))
    node.set("factoryID", str(ensure_factory(root, UUID["filter"])))
    set_timing(node, source_timing(root))
    node.find("baseFlags").text = "8589934608"
    for parameter in list(node.findall("parameter")):
        node.remove(parameter)
    add_parameter(node, "Amount", 1, "8606711824", 7, amount)
    add_parameter(node, "Angle", 2, "8606711824", 0, angle)
    add_parameter(node, "Crop", 3, "8606711808", 0, 0)
    add_common_filter_parameters(node)
    source.append(node)
    return node


def add_noise_filter(root: ET.Element, source: ET.Element, node_id: int,
                     name: str, amount: float = 0.04) -> ET.Element:
    node = ET.SubElement(source, "filter", {
        "name": name,
        "id": str(node_id),
        "factoryID": str(ensure_factory(root, UUID["filter"])),
        "pluginUUID": "C423A28F-C016-4133-B120-22FF2E9A7862",
        "pluginVersion": "1",
        "pluginName": "PAEAddNoise",
        "pluginDynamicParams": "0",
    })
    ET.SubElement(node, "timing", source_timing(root))
    ET.SubElement(node, "baseFlags").text = "8589934608"
    add_parameter(node, "Amount", 1, "8606711824", 0.33, amount)
    add_parameter(node, "Type", 2, "8590000144", 1, 2)
    add_parameter(node, "Monochrome", 3, CHECKBOX_FLAGS, 0, 1)
    add_parameter(node, "Blend Mode", 4, "8590000144", 0, 0)
    add_parameter(node, "Autoanimate", 5, CHECKBOX_FLAGS, 1, 1)
    add_parameter(node, "Random Seed", 6, "8589934612", 25, 25)
    add_parameter(node, "Random Seed", 7, "12889161776", 0, 0)
    add_common_filter_parameters(node)
    return node


def add_echo_filter(root: ET.Element, source: ET.Element, node_id: int,
                    name: str) -> ET.Element:
    node = preset_filter("echo")
    node.set("name", name)
    node.set("id", str(node_id))
    node.set("factoryID", str(ensure_factory(root, UUID["filter"])))
    set_timing(node, source_timing(root))
    node.find("baseFlags").text = "8589934608"
    for parameter in list(node.findall("parameter")):
        node.remove(parameter)
    add_parameter(node, "Delay", 1, "8606711824", 0.1, 0.18)
    add_parameter(node, "Number", 2, "8606711824", 3, 5)
    add_parameter(node, "Decay", 3, "8606711824", 0.5, 0.68)
    add_parameter(node, "Amount", 4, "8606711824", 0.5, 0.7)
    add_common_filter_parameters(node)
    source.append(node)
    return node


def add_wave(root: ET.Element, source: ET.Element, node_id: int,
             name: str = "Wave Only") -> ET.Element:
    filter_id = ensure_factory(root, UUID["filter"])
    node = preset_filter("wave")
    node.set("name", name)
    node.set("id", str(node_id))
    node.set("factoryID", str(filter_id))
    set_timing(node, source_timing(root))
    node.find("baseFlags").text = "8589934608"
    for parameter in list(node.findall("parameter")):
        node.remove(parameter)

    add_parameter(node, "Amplitude", 1, "8606711824", 8, 8)
    add_parameter(node, "Wavelength", 2, "8606711824", 180, 180)
    offset = ET.SubElement(node, "parameter", {
        "name": "Offset", "id": "3", "flags": "8606711824",
    })
    curve = ET.SubElement(offset, "curve", {"type": "1", "default": "0", "value": "0"})
    ET.SubElement(curve, "numberOfKeypoints").text = "2"
    ET.SubElement(curve, "min").text = "-500"
    ET.SubElement(curve, "max").text = "500"
    first = ET.SubElement(curve, "keypoint", {"interpolation": "1", "flags": "32"})
    ET.SubElement(first, "time").text = "0 1 1 0"
    ET.SubElement(first, "value").text = "0"
    second = ET.SubElement(curve, "keypoint", {"interpolation": "1", "flags": "32"})
    ET.SubElement(second, "time").text = "15119104 7680000 1 0"  # frame 59 at 29.97 fps
    ET.SubElement(second, "value").text = "160"
    add_parameter(node, "Vertical", 4, "12884901904", 0, 0)
    add_parameter(node, "Repeat Edges", 5, "12884901888", 1, 1)
    add_common_filter_parameters(node)
    source.append(node)
    return node


def add_ripple(root: ET.Element, source: ET.Element, node_id: int,
               name: str = "Circular Ripple Only") -> ET.Element:
    filter_id = ensure_factory(root, UUID["filter"])
    node = preset_filter("ripple")
    node.set("name", name)
    node.set("id", str(node_id))
    node.set("factoryID", str(filter_id))
    set_timing(node, source_timing(root))
    node.find("baseFlags").text = "8589934608"
    for parameter in list(node.findall("parameter")):
        node.remove(parameter)

    # A real compound point is required.  An empty Center parameter resolves
    # to the corner and makes the circular rings look like a one-way wave.
    center = ET.SubElement(node, "parameter", {
        "name": "Center", "id": "1", "flags": "8589938688",
    })
    ET.SubElement(center, "foldFlags").text = "15"
    add_parameter(center, "X", 1, "8606711824", 0.5, 0.5)
    add_parameter(center, "Y", 2, "8606711824", 0.5, 0.5)
    add_parameter(node, "Amplitude", 2, "8606711824", 0, 0)
    add_parameter(node, "Crop", 3, "8606711808", 0, 0)
    add_common_filter_parameters(node)
    source.append(node)
    return node


def add_strobe(root: ET.Element, source: ET.Element, node_id: int,
               rate: float = 3) -> ET.Element:
    """Hold the fully distorted result at a bounded number of updates/second."""
    filter_id = ensure_factory(root, UUID["filter"])
    node = preset_filter("strobe")
    node.set("name", "Stop Motion Hold")
    node.set("id", str(node_id))
    node.set("factoryID", str(filter_id))
    set_timing(node, source_timing(root))
    node.find("baseFlags").text = "8589934608"
    for parameter in list(node.findall("parameter")):
        node.remove(parameter)

    # These IDs and flags come from a Strobe preset saved by Motion itself.
    # Strobe Rate is measured in updates per second; Mix=1 holds the complete
    # rendered result rather than blending continuous frames back in.
    add_parameter(node, "Strobe Rate", 1, "12884901904", 15, rate)
    add_parameter(node, "Mix", 10001, "12884901888", 1, 1)
    add_parameter(node, "Flip", 10002, "8594194464", 0, 1)
    add_parameter(node, "Input Points", 10003, "8594194464", 1, 0)
    source.append(node)
    return node


def add_rate(root: ET.Element, source: ET.Element, node_id: int,
             target_id: int | str, channel: str,
             name: str = "Rate Motion") -> ET.Element:
    """Add Motion's native Rate behavior to a filter parameter."""
    factory_id = ensure_factory(root, UUID["rate"])
    node = ET.SubElement(source, "behavior", {
        "name": name,
        "id": str(node_id),
        "factoryID": str(factory_id),
    })
    ET.SubElement(node, "channelBehavior", {
        "affectingFactory": UUID["filter"],
        "affectingChannel": channel,
        "sliderRange": "1000",
    })
    ET.SubElement(node, "timing", LONG_TIMING)
    ET.SubElement(node, "baseFlags").text = "8589934608"
    add_parameter(node, "Affecting Object (Hidden)", 199, "77309476882", 0, target_id)
    add_parameter(node, "Rate", 200, "8589934608", 0, 80)
    return node


def add_wriggle(root: ET.Element, source: ET.Element, node_id: int) -> ET.Element:
    factory_id = ensure_factory(root, UUID["wriggle"])
    node = ET.SubElement(source, "behavior", {
        "name": "Whole Frame Wriggle",
        "id": str(node_id),
        "factoryID": str(factory_id),
    })
    ET.SubElement(node, "channelBehavior", {
        "affectingFactory": UUID["image"],
        "affectingChannel": "./1/100/101",
        "sliderRange": "40",
    })
    ET.SubElement(node, "timing", LONG_TIMING)
    ET.SubElement(node, "baseFlags").text = "8589934608"
    add_parameter(node, "Affecting Object (Hidden)", 199, "77309476882", 0, source.get("id"))
    add_parameter(node, "Amount", 200, "8589934608", 100, 4)
    add_parameter(node, "Frequency", 203, "8589934608", 1, 5)
    add_parameter(node, "Noisiness", 207, "8589934608", 0.5, 0.25)
    add_parameter(node, "Random Seed", 209, "8589934592", node_id, 18473)
    return node


def add_wriggle_target(root: ET.Element, source: ET.Element, node_id: int,
                       target_factory: str, target_channel: str, name: str,
                       amount: float, frequency: float, noisiness: float,
                       *, target_id: int | str | None = None,
                       slider_range: float = 100) -> ET.Element:
    factory_id = ensure_factory(root, UUID["wriggle"])
    node = ET.SubElement(source, "behavior", {
        "name": name,
        "id": str(node_id),
        "factoryID": str(factory_id),
    })
    ET.SubElement(node, "channelBehavior", {
        "affectingFactory": target_factory,
        "affectingChannel": target_channel,
        "sliderRange": str(slider_range),
    })
    ET.SubElement(node, "timing", source_timing(root))
    ET.SubElement(node, "baseFlags").text = "8589934608"
    add_parameter(node, "Affecting Object (Hidden)", 199, "77309476882", 0,
                  target_id if target_id is not None else source.get("id"))
    add_parameter(node, "Amount", 200, "8589934608", amount, amount)
    add_parameter(node, "Frequency", 203, "8589934608", frequency, frequency)
    add_parameter(node, "Noisiness", 207, "8589934608", noisiness, noisiness)
    add_parameter(node, "Random Seed", 209, "8589934592", node_id, node_id)
    return node


def add_overshoot(root: ET.Element, source: ET.Element, node_id: int,
                  target_factory: str, target_channel: str, name: str,
                  start_value: float, ramp_duration: float,
                  acceleration: float,
                  *, target_id: int | str | None = None,
                  slider_range: float = 4) -> ET.Element:
    """Add Motion's one-shot Overshoot behavior for a punch or reveal."""
    factory_id = ensure_factory(root, UUID["overshoot"])
    node = ET.SubElement(source, "behavior", {
        "name": name,
        "id": str(node_id),
        "factoryID": str(factory_id),
    })
    ET.SubElement(node, "channelBehavior", {
        "affectingFactory": target_factory,
        "affectingChannel": target_channel,
        "sliderRange": str(slider_range),
    })
    ET.SubElement(node, "timing", source_timing(root))
    ET.SubElement(node, "baseFlags").text = "8589934608"
    add_parameter(node, "Affecting Object (Hidden)", 199, "77326254098", 0,
                  target_id if target_id is not None else source.get("id"))
    add_parameter(node, "Start Value", 202, "8606711824", 0, start_value)
    add_parameter(node, "Ramp Duration", 205, "8606711824", 0.35, ramp_duration)
    add_parameter(node, "Acceleration", 204, "8606711824", 0, acceleration)
    return node


def add_oscillate_rotation(root: ET.Element, source: ET.Element, node_id: int) -> ET.Element:
    return add_oscillate(root, source, node_id, UUID["image"], "./1/100/109/3",
                         "Whole Frame Rotation Oscillate", 1.7453292519943295,
                         120, 0, slider_range=6.2831853071795862)


def add_oscillate(root: ET.Element, source: ET.Element, node_id: int,
                  target_factory: str, target_channel: str, name: str,
                  amplitude: float, speed: float, wave_shape: int = 0,
                  half_range: int = 0,
                  target_id: int | str | None = None,
                  slider_range: float | None = None) -> ET.Element:
    factory_id = ensure_factory(root, UUID["oscillate"])
    node = ET.SubElement(source, "behavior", {
        "name": name,
        "id": str(node_id),
        "factoryID": str(factory_id),
    })
    ET.SubElement(node, "channelBehavior", {
        "affectingFactory": target_factory,
        "affectingChannel": target_channel,
        "sliderRange": str(amplitude if slider_range is None else slider_range),
    })
    ET.SubElement(node, "timing", source_timing(root))
    ET.SubElement(node, "baseFlags").text = "8589934608"
    add_parameter(node, "Affecting Object (Hidden)", 199, "77309476882", 0,
                  target_id if target_id is not None else source.get("id"))
    add_parameter(node, "Wave Shape", 205, "12884967440", 0, wave_shape)
    add_parameter(node, "Phase", 200, "12901679120", 0, 0)
    add_parameter(node, "Amplitude", 201, "12901679120", amplitude, amplitude)
    add_parameter(node, "Speed", 202, "8589934608", speed, speed)
    add_parameter(node, "Half Range", 206, CHECKBOX_FLAGS, half_range, half_range)
    return node


def add_strength_rig(root: ET.Element, mappings: list[dict], default: float,
                     *, rig_id: int = 810001, widget_id: int = 810002,
                     behavior_id_base: int = 811000,
                     widget_name: str = "Strength",
                     control_flags: str = "8606712080",
                     behavior_parent: ET.Element | None = None) -> int:
    rig_factory = ensure_factory(root, UUID["rig"])
    widget_factory = ensure_factory(root, UUID["widget"])
    rig_behavior_factory = ensure_factory(root, UUID["rig_behavior"])
    channel_factory = ensure_factory(root, UUID["channel"])

    rig = ET.Element("scenenode", {"name": "Rig", "id": str(rig_id), "factoryID": str(rig_factory), "version": "5"})
    widget = ET.SubElement(rig, "scenenode", {"name": widget_name, "id": str(widget_id), "factoryID": str(widget_factory), "version": "5"})
    ET.SubElement(widget, "affecting").text = "3"
    ET.SubElement(widget, "snapshot").text = "1"
    ET.SubElement(widget, "snapshot").text = "2"
    ET.SubElement(widget, "flags").text = "0"
    ET.SubElement(widget, "timing", {"in": "0 1 1 0", "out": "-4004 120000 1 0", "offset": "0 1 1 0"})
    ET.SubElement(widget, "foldFlags").text = "0"
    ET.SubElement(widget, "baseFlags").text = "524304"
    ET.SubElement(widget, "parameter", {"name": "Properties", "id": "1", "flags": "8589938704"})
    obj = ET.SubElement(widget, "parameter", {"name": "Object", "id": "2", "flags": "8589938704"})
    options = ET.SubElement(obj, "parameter", {"name": "Options", "id": "103", "flags": "8589938688"})
    add_parameter(options, "Range Minimum", 104, "8606711824", 0, 0)
    add_parameter(options, "Range Maximum", 105, "8606711824", 100, 100)
    add_parameter(obj, "Hidden", 102, "8606711824", 0, 0)
    snapshots = ET.SubElement(obj, "parameter", {"name": "Snapshots", "id": "101", "flags": "8589938706"})
    for snap_id, value in ((1, 0), (2, 1)):
        snap = ET.SubElement(snapshots, "parameter", {"name": "Snapshots", "id": str(snap_id), "flags": "8589938704"})
        add_parameter(snap, "Value", 1, "8589934608", 0, value)
        add_parameter(snap, "Interpolation", 2, "8590000144", 1, 1)
    add_parameter(obj, "Strength", 100, control_flags, 0, default)
    ET.SubElement(rig, "flags").text = "0"
    ET.SubElement(rig, "timing", LONG_TIMING)
    ET.SubElement(rig, "foldFlags").text = "0"
    ET.SubElement(rig, "baseFlags").text = "524304"
    ET.SubElement(rig, "parameter", {"name": "Properties", "id": "1", "flags": "8589938704"})
    ET.SubElement(rig, "parameter", {"name": "Object", "id": "2", "flags": "8589938704"})

    sc = scene(root)
    first_layer_index = next(i for i, child in enumerate(list(sc)) if child.tag == "layer")
    sc.insert(first_layer_index, rig)

    source = behavior_parent if behavior_parent is not None else effect_source(root)
    for index, mapping in enumerate(mappings, start=1):
        behavior = ET.SubElement(source, "behavior", {
            "name": f"{widget_name} Mapping {index}",
            "id": str(behavior_id_base + index),
            "factoryID": str(rig_behavior_factory),
        })
        ET.SubElement(behavior, "channelBehavior", {
            "affectingFactory": mapping["factory_uuid"],
            "affectingChannel": mapping["channel"],
            "sliderRange": str(mapping["slider_range"]),
        })
        ET.SubElement(behavior, "timing", LONG_TIMING)
        ET.SubElement(behavior, "baseFlags").text = "8589934610"
        add_parameter(behavior, "Affecting Object (Hidden)", 199, "77309476882", 0, mapping["target_id"])
        add_parameter(behavior, "Widget", 200, "77309476880", 0, widget_id)
        mapped = ET.SubElement(behavior, "parameter", {"name": "Snapshots", "id": "202", "flags": "8590004242"})
        ET.SubElement(mapped, "flags").text = "8590004242"
        minimum, maximum = mapping["min"], mapping["max"]
        start = mapping.get("start", minimum)
        end = mapping.get("end", maximum)
        for snapshot_id, value in ((1, start), (2, end)):
            parameter = ET.SubElement(mapped, "parameter", {
                "name": mapping["name"],
                "id": str(snapshot_id),
                "factoryID": str(channel_factory),
            })
            ET.SubElement(parameter, "flags").text = "8606711824"
            curve = ET.SubElement(parameter, "curve", {"type": "1", "default": str(mapping["default"]), "value": str(value)})
            ET.SubElement(curve, "min").text = str(minimum)
            ET.SubElement(curve, "max").text = str(maximum)
    return widget_id


def set_project_loop(root: ET.Element, loop_frame: int) -> None:
    """Use Apple's numeric type 8 Project Loop End marker."""
    marker_set = scene(root).find("timemarkerset")
    for marker in list(marker_set):
        if marker.findtext("type") == "8":
            marker_set.remove(marker)
    marker = ET.SubElement(marker_set, "timemarker")
    ET.SubElement(marker, "inpoint").text = f"{256256 * loop_frame} 7680000 1 0"
    ET.SubElement(marker, "color").text = "1"
    ET.SubElement(marker, "type").text = "8"


def prepare_clean(base: str, long_span: bool) -> ET.Element:
    root = parse_document(BASES[base])
    clear_publish(root)
    clear_rigs(root)
    source = effect_source(root)
    clear_effect_nodes(source)
    if long_span:
        set_timing(source, LONG_TIMING)
        set_timing(group_layer(root), LONG_TIMING)
    return root


def build_wave(stop_motion: bool = False) -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    # Motion processes stacked filters from the bottom of the Layers list
    # upward.  Writing Strobe first puts it above Wave, so it samples and holds
    # the completed distortion instead of merely quantizing Wave's Offset.
    strobe = add_strobe(root, source, 820004) if stop_motion else None
    wave_name = "Wave Stop Motion Only" if stop_motion else "Wave Only"
    wave = add_wave(root, source, 820001, wave_name)
    # Rate is proven in Apple's Heat effect and keeps Offset moving without a
    # keyframed duration.  The rigs turn broad native ranges into useful
    # subtitle-oriented 0–100 controls.
    offset = wave.find("parameter[@id='3']")
    for child in list(offset):
        offset.remove(child)
    offset.attrib.clear()
    offset.attrib.update({
        "name": "Offset", "id": "3", "flags": "8606711824",
        "default": "0", "value": "0",
    })
    motion = add_rate(root, source, 820002, wave.get("id"), "./3", "Wave Motion")
    strength_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 100,
        "target_id": wave.get("id"), "name": "Amplitude", "default": 8,
        "min": 0, "max": 30,
    }], default=0.27, rig_id=820100, widget_id=820101,
        behavior_id_base=820110, widget_name="Wave Strength")
    size_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./2", "slider_range": 1000,
        "target_id": wave.get("id"), "name": "Wavelength", "default": 180,
        "min": 80, "max": 480,
    }], default=0.25, rig_id=820200, widget_id=820201,
        behavior_id_base=820210, widget_name="Wave Size")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["rate"], "channel": "./200", "slider_range": 400,
        "target_id": motion.get("id"), "name": "Rate", "default": 24,
        "min": 0, "max": 120,
    }], default=0.20, rig_id=820300, widget_id=820301,
        behavior_id_base=820310, widget_name="Wave Speed")
    stop_speed_widget = None
    if strobe is not None:
        stop_speed_widget = add_strength_rig(root, [{
            "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 60,
            "target_id": strobe.get("id"), "name": "Strobe Rate", "default": 3,
            "min": 1, "max": 12,
        }], default=2 / 11, rig_id=820400, widget_id=820401,
            behavior_id_base=820410, widget_name="Stop Motion Speed")
    settings = scene(root).find("publishSettings")
    wave.find("parameter[@id='4']").set("value", "1")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, size_widget, "./2/100", "Wavelength")
    publish(settings, speed_widget, "./2/100", "Speed")
    if stop_speed_widget is not None:
        publish(settings, stop_speed_widget, "./2/100", "Stop Motion Speed")
    publish(settings, wave.get("id"), "./4", "Vertical Direction")

    set_project_loop(root, 8990)
    return root


def build_underwater() -> ET.Element:
    root = parse_document(BASES["underwater"])
    settings = clear_publish(root)
    clear_rigs(root)
    source = effect_source(root)
    for child in list(source):
        if child.tag == "behavior":
            source.remove(child)
    filt = source.find("filter[@pluginUUID='9FA1F483-1E09-4DD0-870F-C32777D7F1B0']")
    filt.set("name", "Underwater Only")
    size_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 10,
        "target_id": filt.get("id"), "name": "Size", "default": 2.5,
        "min": 0.75, "max": 6,
    }], default=0.32, rig_id=821100, widget_id=821101,
        behavior_id_base=821110, widget_name="Ripple Size")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./2", "slider_range": 1.5,
        "target_id": filt.get("id"), "name": "Speed", "default": 0.45,
        "min": 0, "max": 1.5,
    }], default=0.30, rig_id=821200, widget_id=821201,
        behavior_id_base=821210, widget_name="Underwater Speed")
    strength_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./3", "slider_range": 1000,
        "target_id": filt.get("id"), "name": "Refraction", "default": 8,
        "min": 0, "max": 80,
    }], default=0.10, rig_id=821300, widget_id=821301,
        behavior_id_base=821310, widget_name="Underwater Strength")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, size_widget, "./2/100", "Ripple Size")
    publish(settings, speed_widget, "./2/100", "Speed")
    set_project_loop(root, 8990)
    return root


def build_ripple(stop_motion: bool = False) -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    # Strobe is written above Ripple so the finished ripple silhouette is held.
    strobe = add_strobe(root, source, 830004) if stop_motion else None
    ripple_name = "Circular Ripple Stop Motion Only" if stop_motion else "Circular Ripple Only"
    filt = add_ripple(root, source, 830001, ripple_name)
    motion = add_oscillate(root, source, 830002, UUID["filter"], "./2",
                           "Circular Ripple Motion", 8, 48, 0, 1,
                           filt.get("id"), slider_range=32)
    settings = scene(root).find("publishSettings")
    strength_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["oscillate"], "channel": "./201", "slider_range": 32,
        "target_id": motion.get("id"), "name": "Amplitude", "default": 8,
        "min": 0, "max": 32,
    }], default=0.25, rig_id=830100, widget_id=830101,
        behavior_id_base=830110, widget_name="Ripple Strength")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["oscillate"], "channel": "./202", "slider_range": 240,
        "target_id": motion.get("id"), "name": "Speed", "default": 48,
        "min": 12, "max": 240,
    }], default=0.16, rig_id=830200, widget_id=830201,
        behavior_id_base=830210, widget_name="Ripple Speed")
    stop_speed_widget = None
    if strobe is not None:
        stop_speed_widget = add_strength_rig(root, [{
            "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 60,
            "target_id": strobe.get("id"), "name": "Strobe Rate", "default": 3,
            "min": 1, "max": 12,
        }], default=2 / 11, rig_id=830300, widget_id=830301,
            behavior_id_base=830310, widget_name="Stop Motion Speed")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, speed_widget, "./2/100", "Speed")
    if stop_speed_widget is not None:
        publish(settings, stop_speed_widget, "./2/100", "Stop Motion Speed")
    publish(settings, filt.get("id"), "./1", "Center")
    set_project_loop(root, 8990)
    return root


def build_natural() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    wriggle = add_wriggle(root, source, 840001)
    strength_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["wriggle"], "channel": "./200", "slider_range": 40,
        "target_id": wriggle.get("id"), "name": "Amount", "default": 100,
        "min": 0, "max": 24,
    }], default=0.25, rig_id=840100, widget_id=840101,
        behavior_id_base=840110, widget_name="Shake Strength")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["wriggle"], "channel": "./203", "slider_range": 20,
        "target_id": wriggle.get("id"), "name": "Frequency", "default": 2.5,
        "min": 0.5, "max": 8,
    }], default=0.27, rig_id=840200, widget_id=840201,
        behavior_id_base=840210, widget_name="Shake Speed")
    irregularity_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["wriggle"], "channel": "./207", "slider_range": 1,
        "target_id": wriggle.get("id"), "name": "Noisiness", "default": 0.5,
        "min": 0, "max": 1,
    }], default=0.35, rig_id=840300, widget_id=840301,
        behavior_id_base=840310, widget_name="Irregularity")
    settings = scene(root).find("publishSettings")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, irregularity_widget, "./2/100", "Irregularity")
    set_project_loop(root, 8990)
    return root


def build_rotation() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    osc = add_oscillate_rotation(root, source, 850001)
    strength_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["oscillate"], "channel": "./201", "slider_range": 6.283185307179586,
        "target_id": osc.get("id"), "name": "Amplitude", "default": 1.7453292519943295,
        "min": 0, "max": 0.10471975511965978,
    }], default=0.20, rig_id=850100, widget_id=850101,
        behavior_id_base=850110, widget_name="Rotation Strength")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["oscillate"], "channel": "./202", "slider_range": 1000,
        "target_id": osc.get("id"), "name": "Speed", "default": 120,
        "min": 30, "max": 360,
    }], default=0.27, rig_id=850200, widget_id=850201,
        behavior_id_base=850210, widget_name="Rotation Speed")
    settings = scene(root).find("publishSettings")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, speed_widget, "./2/100", "Speed")
    set_project_loop(root, 8990)
    return root


def build_earthquake() -> ET.Element:
    root = parse_document(BASES["earthquake"])
    settings = clear_publish(root)
    clear_rigs(root)
    source = effect_source(root)
    for child in list(source):
        if child.tag == "behavior":
            source.remove(child)
    filt = source.find("filter[@pluginUUID='DEB7CD03-0C92-416A-B42A-656FB37530A1']")
    filt.set("name", "Earthquake Only")
    layers = filt.find("parameter[@id='4']")
    curve = layers.find("curve")
    if curve is not None:
        curve.set("value", "3")
    strength_widget = add_strength_rig(root, [
        {"factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 10,
         "target_id": filt.get("id"), "name": "Twist", "default": 0.1,
         "min": 0, "max": 0.8},
        {"factory_uuid": UUID["filter"], "channel": "./2", "slider_range": 10,
         "target_id": filt.get("id"), "name": "Horizontal Shake", "default": 0.1,
         "min": 0, "max": 1.5},
        {"factory_uuid": UUID["filter"], "channel": "./3", "slider_range": 10,
         "target_id": filt.get("id"), "name": "Vertical Shake", "default": 0.1,
         "min": 0, "max": 1.0},
    ], default=0.15, rig_id=860100, widget_id=860101,
        behavior_id_base=860110, widget_name="Earthquake Strength")
    afterimage_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./4", "slider_range": 8,
        "target_id": filt.get("id"), "name": "Layers", "default": 1,
        "min": 1, "max": 5,
    }], default=0.20, rig_id=860200, widget_id=860201,
        behavior_id_base=860210, widget_name="Afterimage")
    speed = add_rate(root, source, 860003, filt.get("id"), "./6",
                     "Earthquake Motion Speed")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["rate"], "channel": "./200", "slider_range": 30,
        "target_id": speed.get("id"), "name": "Rate", "default": 6,
        "min": 0, "max": 30,
    }], default=0.20, rig_id=860300, widget_id=860301,
        behavior_id_base=860310, widget_name="Earthquake Speed")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, afterimage_widget, "./2/100", "Afterimage")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, filt.get("id"), "./5", "Epicenter")
    set_project_loop(root, 8990)
    return root


def build_text_boil() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    strobe = add_strobe(root, source, 870003, rate=6)
    filt = add_underwater_filter(
        root, source, 870001, "Text Boil Stop Motion Only",
        size=1.1, speed=0.6, refraction=9,
    )
    strength_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./3", "slider_range": 1000,
        "target_id": filt.get("id"), "name": "Refraction", "default": 9,
        "min": 0, "max": 48,
    }], default=0.19, rig_id=870100, widget_id=870101,
        behavior_id_base=870110, widget_name="Boil Strength")
    size_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 10,
        "target_id": filt.get("id"), "name": "Size", "default": 1.1,
        "min": 0.4, "max": 3.5,
    }], default=0.23, rig_id=870200, widget_id=870201,
        behavior_id_base=870210, widget_name="Boil Size")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./2", "slider_range": 2,
        "target_id": filt.get("id"), "name": "Speed", "default": 0.6,
        "min": 0, "max": 1.8,
    }], default=1 / 3, rig_id=870300, widget_id=870301,
        behavior_id_base=870310, widget_name="Boil Speed")
    stop_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 60,
        "target_id": strobe.get("id"), "name": "Strobe Rate", "default": 6,
        "min": 1, "max": 12,
    }], default=5 / 11, rig_id=870400, widget_id=870401,
        behavior_id_base=870410, widget_name="Stop Motion Speed")
    settings = scene(root).find("publishSettings")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, size_widget, "./2/100", "Distortion Size")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, stop_widget, "./2/100", "Stop Motion Speed")
    set_project_loop(root, 8990)
    return root


def build_impact_punch() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    blur = add_directional_blur_filter(
        root, source, 880001, "Impact Directional Blur", amount=0, angle=0,
    )
    punch = add_overshoot(
        root, source, 880002, UUID["image"], "./1/100/105",
        "Impact Punch Only", 0.18, 0.26, 0.9,
        target_id=source.get("id"), slider_range=4,
    )
    blur_motion = add_overshoot(
        root, source, 880003, UUID["filter"], "./1",
        "Impact Blur Falloff", 14, 0.22, 0.2,
        target_id=blur.get("id"), slider_range=300,
    )
    strength_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["overshoot"], "channel": "./202", "slider_range": 4,
        "target_id": punch.get("id"), "name": "Start Value", "default": 0.18,
        "min": 0, "max": 0.35,
    }], default=0.45, rig_id=880100, widget_id=880101,
        behavior_id_base=880110, widget_name="Punch Strength")
    speed_widget = add_strength_rig(root, [
        {
            "factory_uuid": UUID["overshoot"], "channel": "./205", "slider_range": 2,
            "target_id": punch.get("id"), "name": "Ramp Duration", "default": 0.26,
            "min": 0.08, "max": 0.6, "start": 0.6, "end": 0.08,
        },
        {
            "factory_uuid": UUID["overshoot"], "channel": "./205", "slider_range": 2,
            "target_id": blur_motion.get("id"), "name": "Ramp Duration", "default": 0.22,
            "min": 0.08, "max": 0.6, "start": 0.52, "end": 0.08,
        },
    ], default=0.55, rig_id=880200, widget_id=880201,
        behavior_id_base=880210, widget_name="Punch Speed")
    bounce_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["overshoot"], "channel": "./204", "slider_range": 4,
        "target_id": punch.get("id"), "name": "Acceleration", "default": 0.9,
        "min": 0, "max": 2,
    }], default=0.45, rig_id=880300, widget_id=880301,
        behavior_id_base=880310, widget_name="Punch Bounce")
    blur_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["overshoot"], "channel": "./202", "slider_range": 300,
        "target_id": blur_motion.get("id"), "name": "Start Value", "default": 14,
        "min": 0, "max": 36,
    }], default=0.30, rig_id=880400, widget_id=880401,
        behavior_id_base=880410, widget_name="Punch Blur")
    settings = scene(root).find("publishSettings")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, bounce_widget, "./2/100", "Bounce")
    publish(settings, blur_widget, "./2/100", "Blur")
    set_project_loop(root, 8990)
    return root


def build_elastic_wobble() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    horizontal = add_overshoot(
        root, source, 890001, UUID["image"], "./1/100/105/1",
        "Elastic X", 0.22, 0.48, 1.1,
        target_id=source.get("id"), slider_range=4,
    )
    vertical = add_overshoot(
        root, source, 890002, UUID["image"], "./1/100/105/2",
        "Elastic Y", -0.16, 0.48, 1.1,
        target_id=source.get("id"), slider_range=4,
    )
    strength_widget = add_strength_rig(root, [
        {
            "factory_uuid": UUID["overshoot"], "channel": "./202", "slider_range": 4,
            "target_id": horizontal.get("id"), "name": "Start Value", "default": 0.22,
            "min": 0, "max": 0.35,
        },
        {
            "factory_uuid": UUID["overshoot"], "channel": "./202", "slider_range": 4,
            "target_id": vertical.get("id"), "name": "Start Value", "default": -0.16,
            "min": -0.28, "max": 0, "start": 0, "end": -0.28,
        },
    ], default=0.45, rig_id=890100, widget_id=890101,
        behavior_id_base=890110, widget_name="Elastic Strength")
    speed_widget = add_strength_rig(root, [
        {
            "factory_uuid": UUID["overshoot"], "channel": "./205", "slider_range": 2,
            "target_id": horizontal.get("id"), "name": "Ramp Duration", "default": 0.48,
            "min": 0.14, "max": 0.8, "start": 0.8, "end": 0.14,
        },
        {
            "factory_uuid": UUID["overshoot"], "channel": "./205", "slider_range": 2,
            "target_id": vertical.get("id"), "name": "Ramp Duration", "default": 0.48,
            "min": 0.14, "max": 0.8, "start": 0.8, "end": 0.14,
        },
    ], default=0.45, rig_id=890200, widget_id=890201,
        behavior_id_base=890210, widget_name="Elastic Speed")
    bounce_widget = add_strength_rig(root, [
        {
            "factory_uuid": UUID["overshoot"], "channel": "./204", "slider_range": 4,
            "target_id": horizontal.get("id"), "name": "Acceleration", "default": 1.1,
            "min": 0, "max": 2,
        },
        {
            "factory_uuid": UUID["overshoot"], "channel": "./204", "slider_range": 4,
            "target_id": vertical.get("id"), "name": "Acceleration", "default": 1.1,
            "min": 0, "max": 2,
        },
    ], default=0.55, rig_id=890300, widget_id=890301,
        behavior_id_base=890310, widget_name="Elastic Bounce")
    settings = scene(root).find("publishSettings")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, bounce_widget, "./2/100", "Bounce")
    set_project_loop(root, 8990)
    return root


def build_glitch_slice() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    filt = add_bad_tv_filter(root, source, 900001, "Glitch Slice Only")
    roll = add_rate(root, source, 900002, filt.get("id"), "./2", "Glitch Roll Speed")
    strength_widget = add_strength_rig(root, [
        {
            "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 200,
            "target_id": filt.get("id"), "name": "Waviness", "default": 18,
            "min": 0, "max": 80,
        },
        {
            "factory_uuid": UUID["filter"], "channel": "./10001", "slider_range": 1,
            "target_id": filt.get("id"), "name": "Mix", "default": 1,
            "min": 0, "max": 1,
        },
    ], default=0.28, rig_id=900100, widget_id=900101,
        behavior_id_base=900110, widget_name="Glitch Strength")
    size_widget = add_strength_rig(root, [
        {
            "factory_uuid": UUID["filter"], "channel": "./7", "slider_range": 20,
            "target_id": filt.get("id"), "name": "Scan Line Thickness", "default": 3,
            "min": 1, "max": 10,
        },
        {
            "factory_uuid": UUID["filter"], "channel": "./8", "slider_range": 20,
            "target_id": filt.get("id"), "name": "Scan Line Distance", "default": 6,
            "min": 3, "max": 14,
        },
    ], default=0.30, rig_id=900200, widget_id=900201,
        behavior_id_base=900210, widget_name="Slice Size")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["rate"], "channel": "./200", "slider_range": 400,
        "target_id": roll.get("id"), "name": "Rate", "default": 60,
        "min": 0, "max": 240,
    }], default=0.25, rig_id=900300, widget_id=900301,
        behavior_id_base=900310, widget_name="Glitch Speed")
    rgb_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./4", "slider_range": 1,
        "target_id": filt.get("id"), "name": "Color Synch", "default": 0.2,
        "min": 0, "max": 1,
    }], default=0.20, rig_id=900400, widget_id=900401,
        behavior_id_base=900410, widget_name="RGB Split")
    settings = scene(root).find("publishSettings")
    publish(settings, strength_widget, "./2/100", "Strength")
    publish(settings, size_widget, "./2/100", "Slice Size")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, rgb_widget, "./2/100", "RGB Split")
    set_project_loop(root, 8990)
    return root


def build_echo_trail() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    echo = add_echo_filter(root, source, 910001, "Echo Trail Only")
    movement = add_oscillate(
        root, source, 910002, UUID["image"], "./1/100/101/1",
        "Echo Trail Motion", 10, 60, target_id=source.get("id"), slider_range=80,
    )
    movement_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["oscillate"], "channel": "./201", "slider_range": 80,
        "target_id": movement.get("id"), "name": "Amplitude", "default": 10,
        "min": 0, "max": 40,
    }], default=0.25, rig_id=910100, widget_id=910101,
        behavior_id_base=910110, widget_name="Trail Movement")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["oscillate"], "channel": "./202", "slider_range": 1000,
        "target_id": movement.get("id"), "name": "Speed", "default": 60,
        "min": 12, "max": 240,
    }], default=0.21, rig_id=910200, widget_id=910201,
        behavior_id_base=910210, widget_name="Trail Speed")
    length_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./2", "slider_range": 20,
        "target_id": echo.get("id"), "name": "Number", "default": 5,
        "min": 1, "max": 12,
    }], default=4 / 11, rig_id=910300, widget_id=910301,
        behavior_id_base=910310, widget_name="Trail Length")
    spacing_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 1,
        "target_id": echo.get("id"), "name": "Delay", "default": 0.18,
        "min": 0.1, "max": 0.6,
    }], default=0.16, rig_id=910400, widget_id=910401,
        behavior_id_base=910410, widget_name="Trail Spacing")
    decay_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./3", "slider_range": 1,
        "target_id": echo.get("id"), "name": "Decay", "default": 0.68,
        "min": 0.1, "max": 0.95,
    }], default=0.68, rig_id=910500, widget_id=910501,
        behavior_id_base=910510, widget_name="Trail Decay")
    settings = scene(root).find("publishSettings")
    publish(settings, movement_widget, "./2/100", "Movement")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, length_widget, "./2/100", "Trail Length")
    publish(settings, spacing_widget, "./2/100", "Spacing")
    publish(settings, decay_widget, "./2/100", "Decay")
    set_project_loop(root, 8990)
    return root


def build_blur_reveal() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    blur = add_directional_blur_filter(
        root, source, 920001, "Blur Reveal Only", amount=0, angle=0,
    )
    reveal = add_overshoot(
        root, source, 920002, UUID["filter"], "./1",
        "Blur Reveal Motion", 60, 0.32, 0.15,
        target_id=blur.get("id"), slider_range=300,
    )
    blur_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["overshoot"], "channel": "./202", "slider_range": 300,
        "target_id": reveal.get("id"), "name": "Start Value", "default": 60,
        "min": 0, "max": 80,
    }], default=0.55, rig_id=920100, widget_id=920101,
        behavior_id_base=920110, widget_name="Reveal Blur")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["overshoot"], "channel": "./205", "slider_range": 2,
        "target_id": reveal.get("id"), "name": "Ramp Duration", "default": 0.32,
        "min": 0.08, "max": 0.9, "start": 0.9, "end": 0.08,
    }], default=0.60, rig_id=920200, widget_id=920201,
        behavior_id_base=920210, widget_name="Reveal Speed")
    angle_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./2", "slider_range": 6.283185307179586,
        "target_id": blur.get("id"), "name": "Angle", "default": 0,
        "min": -1.5707963267948966, "max": 1.5707963267948966,
    }], default=0.50, rig_id=920300, widget_id=920301,
        behavior_id_base=920310, widget_name="Reveal Direction")
    settings = scene(root).find("publishSettings")
    publish(settings, blur_widget, "./2/100", "Blur")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, angle_widget, "./2/100", "Direction")
    set_project_loop(root, 8990)
    return root


def build_print_jitter() -> ET.Element:
    root = prepare_clean("underwater", long_span=True)
    source = effect_source(root)
    grain = add_noise_filter(root, source, 930001, "Print Grain", amount=0.04)
    prism = add_prism_filter(root, source, 930002, "Print Color Offset", amount=4)
    jitter = add_wriggle_target(
        root, source, 930003, UUID["image"], "./1/100/101",
        "Print Jitter Motion", 1.5, 6, 0.8,
        target_id=source.get("id"), slider_range=20,
    )
    jitter_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["wriggle"], "channel": "./200", "slider_range": 20,
        "target_id": jitter.get("id"), "name": "Amount", "default": 1.5,
        "min": 0, "max": 4,
    }], default=0.25, rig_id=930100, widget_id=930101,
        behavior_id_base=930110, widget_name="Print Jitter")
    speed_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["wriggle"], "channel": "./203", "slider_range": 20,
        "target_id": jitter.get("id"), "name": "Frequency", "default": 6,
        "min": 1, "max": 12,
    }], default=5 / 11, rig_id=930200, widget_id=930201,
        behavior_id_base=930210, widget_name="Print Speed")
    color_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 100,
        "target_id": prism.get("id"), "name": "Amount", "default": 4,
        "min": 0, "max": 16,
    }], default=0.25, rig_id=930300, widget_id=930301,
        behavior_id_base=930310, widget_name="Color Offset")
    grain_widget = add_strength_rig(root, [{
        "factory_uuid": UUID["filter"], "channel": "./1", "slider_range": 1,
        "target_id": grain.get("id"), "name": "Amount", "default": 0.04,
        "min": 0, "max": 0.18,
    }], default=0.22, rig_id=930400, widget_id=930401,
        behavior_id_base=930410, widget_name="Print Grain")
    settings = scene(root).find("publishSettings")
    publish(settings, jitter_widget, "./2/100", "Jitter")
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, color_widget, "./2/100", "Color Offset")
    publish(settings, grain_widget, "./2/100", "Grain")
    set_project_loop(root, 8990)
    return root


def build_character_pop_title() -> ET.Element:
    """Adapt Apple's editable Energetic title to a focused Bounce-in preset."""
    root = parse_document(TITLE_BASES["character_pop"])
    settings = scene(root).find("publishSettings")
    for target in list(settings.findall("target")):
        if target.get("name") in {"Build In", "Build Out"}:
            settings.remove(target)

    text_node = next(
        (node for node in root.iter("scenenode") if node.get("name") == "Text"),
        None,
    )
    if text_node is None:
        raise RuntimeError("Character Pop: editable text node was not found")

    # Remove the broad Energetic style selector and its mappings. End Offset
    # does not disable a SequenceText behavior, so remove the other native
    # sequences while preserving the editable text and style nodes.
    sc = scene(root)
    for child in list(sc):
        if child.tag == "scenenode" and child.get("id") == "986859677":
            sc.remove(child)
    obsolete_widget_ids = {"986859678", "987267761"}
    for parent in root.iter():
        for child in list(parent):
            if child.tag != "behavior":
                continue
            widget = child.find("parameter[@name='Widget'][@id='200']")
            if widget is not None and widget.get("value") in obsolete_widget_ids:
                parent.remove(child)

    bounce = None
    for behavior in list(text_node.findall("behavior")):
        controls = behavior.find("parameter[@name='Controls'][@id='201']")
        end_offset = controls.find("parameter[@name='End Offset'][@id='213']") if controls is not None else None
        if end_offset is None:
            continue
        if behavior.get("name") == "Bounce In":
            if bounce is not None:
                raise RuntimeError("Character Pop: duplicate Bounce In behavior")
            bounce = behavior
            end_offset.set("value", "0")
        else:
            text_node.remove(behavior)
    if bounce is None:
        raise RuntimeError("Character Pop: Bounce In text behavior was not found")

    speed_widget = add_strength_rig(root, [{
        "factory_uuid": "9279a0e120d64a82b26b4cf79391ff47",
        "channel": "./201/213", "slider_range": 100,
        "target_id": bounce.get("id"), "name": "End Offset", "default": 0,
        "min": 0, "max": 18,
    }], default=0.45, rig_id=940100, widget_id=940101,
        behavior_id_base=940110, widget_name="Character Pop Speed",
        behavior_parent=text_node)
    spread_widget = add_strength_rig(root, [{
        "factory_uuid": "9279a0e120d64a82b26b4cf79391ff47",
        "channel": "./201/204", "slider_range": 100,
        "target_id": bounce.get("id"), "name": "Spread", "default": 0,
        "min": 0, "max": 60,
    }], default=0.30, rig_id=940200, widget_id=940201,
        behavior_id_base=940210, widget_name="Character Pop Spread",
        behavior_parent=text_node)
    publish(settings, speed_widget, "./2/100", "Speed")
    publish(settings, spread_widget, "./2/100", "Spread")
    return root


EFFECT_SPECS = [
    {
        "name": "Wave", "builder": build_wave, "expected": "Wave Only",
        "plugins": {"C67E6AD5-C16B-40CE-AA72-A4F88EDDD990"},
        "publish_count": 4, "stop_motion": False,
    },
    {
        "name": "Underwater Wobble", "builder": build_underwater, "expected": "Underwater Only",
        "plugins": {"9FA1F483-1E09-4DD0-870F-C32777D7F1B0"},
        "publish_count": 3, "stop_motion": False,
    },
    {
        "name": "Circular Ripple", "builder": build_ripple, "expected": "Circular Ripple Only",
        "plugins": {"F6D546C6-5F27-4E9D-9814-960565D6F403"},
        "publish_count": 3, "stop_motion": False,
    },
    {
        "name": "Wave Stop Motion", "builder": lambda: build_wave(True),
        "expected": "Wave Stop Motion Only",
        "plugins": {"C67E6AD5-C16B-40CE-AA72-A4F88EDDD990", STROBE_PLUGIN_UUID},
        "publish_count": 5, "stop_motion": True,
    },
    {
        "name": "Circular Ripple Stop Motion", "builder": lambda: build_ripple(True),
        "expected": "Circular Ripple Stop Motion Only",
        "plugins": {"F6D546C6-5F27-4E9D-9814-960565D6F403", STROBE_PLUGIN_UUID},
        "publish_count": 4, "stop_motion": True,
    },
    {
        "name": "Natural Shake", "builder": build_natural, "expected": "Whole Frame Wriggle",
        "plugins": set(), "publish_count": 3, "stop_motion": False,
    },
    {
        "name": "Rotation Shake", "builder": build_rotation, "expected": "Whole Frame Rotation Oscillate",
        "plugins": set(), "publish_count": 2, "stop_motion": False,
    },
    {
        "name": "Earthquake", "builder": build_earthquake, "expected": "Earthquake Only",
        "plugins": {"DEB7CD03-0C92-416A-B42A-656FB37530A1"},
        "publish_count": 4, "stop_motion": False,
    },
    {
        "name": "Text Boil Stop Motion", "builder": build_text_boil,
        "expected": "Text Boil Stop Motion Only",
        "plugins": {"9FA1F483-1E09-4DD0-870F-C32777D7F1B0", STROBE_PLUGIN_UUID},
        "publish_count": 4, "stop_motion": True, "strobe_rate": "6",
    },
    {
        "name": "Impact Punch", "builder": build_impact_punch,
        "expected": "Impact Punch Only",
        "plugins": {"2E7B1340-5D4F-4015-8AA0-53BEB9F2CA52"},
        "publish_count": 4, "stop_motion": False,
    },
    {
        "name": "Elastic Wobble", "builder": build_elastic_wobble,
        "expected": "Elastic X", "plugins": set(),
        "publish_count": 3, "stop_motion": False,
    },
    {
        "name": "Glitch Slice", "builder": build_glitch_slice,
        "expected": "Glitch Slice Only",
        "plugins": {"32AB5EE1-BACB-4B81-B44E-6D1E643C8D00"},
        "publish_count": 4, "stop_motion": False,
    },
    {
        "name": "Echo Trail", "builder": build_echo_trail,
        "expected": "Echo Trail Only",
        "plugins": {"EA4CD041-900C-4D48-90A6-E64CA1EB60CA"},
        "publish_count": 5, "stop_motion": False,
    },
    {
        "name": "Blur Reveal", "builder": build_blur_reveal,
        "expected": "Blur Reveal Only",
        "plugins": {"2E7B1340-5D4F-4015-8AA0-53BEB9F2CA52"},
        "publish_count": 3, "stop_motion": False,
    },
    {
        "name": "Print Jitter", "builder": build_print_jitter,
        "expected": "Print Jitter Motion",
        "plugins": {
            "5A913CA7-CA5C-4EB5-951C-DDF4EDEC5B65",
            "C423A28F-C016-4133-B120-22FF2E9A7862",
        },
        "publish_count": 4, "stop_motion": False,
    },
]


def serialize(root: ET.Element, document_index: int) -> str:
    # Motion object IDs are document-local.  Preserve Apple's original IDs and
    # placeholder references; changing them can break Final Cut's media binding.
    ET.indent(root, space="\t")
    body = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    return '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE ozxmlscene>\n' + body + "\n"


def validate(path: Path, expected: str) -> None:
    root = ET.parse(path).getroot()
    filters = [node.get("name") for node in root.iter("filter")]
    behaviors = [node.get("name") for node in root.iter("behavior") if not node.get("name", "").startswith("Strength Mapping")]
    names = filters + behaviors
    if expected not in names:
        raise RuntimeError(f"{path.name}: expected {expected!r}, found {names!r}")


OBJECT_TAGS = {"scenenode", "layer", "filter", "behavior", "audio", "footage", "clip", "output", "style"}


def object_index(root: ET.Element) -> dict[str, ET.Element]:
    objects: dict[str, ET.Element] = {}
    for node in root.iter():
        object_id = node.get("id", "")
        if node.tag not in OBJECT_TAGS or not object_id.isdigit() or int(object_id) < 10000:
            continue
        if object_id in objects:
            raise RuntimeError(f"duplicate object ID {object_id}")
        objects[object_id] = node
    return objects


def parameter_at_channel(node: ET.Element, channel: str) -> ET.Element | None:
    if not channel.startswith("./"):
        return None
    for part in channel[2:].split("/"):
        if not part.isdigit():
            return None
        node = next((item for item in node.findall("parameter") if item.get("id") == part), None)
        if node is None:
            return None
    return node


def audit_serialized_references(root: ET.Element, objects: dict[str, ET.Element], label: str) -> None:
    factory_ids = {item.get("id") for item in root.findall("factory")}
    for node in root.iter():
        factory_id = node.get("factoryID")
        if factory_id is not None and factory_id not in factory_ids:
            raise RuntimeError(f"{label}: dangling factory {factory_id}")
        if node.tag == "styleRun":
            style = objects.get(node.get("style"))
            if style is None or style.tag != "style":
                raise RuntimeError(f"{label}: dangling styleRun style {node.attrib}")
        if node.tag != "parameter":
            continue
        name, param_id = node.get("name"), node.get("id")
        if (name, param_id) in {
            ("Affecting Object (Hidden)", "199"), ("Widget", "200"),
            ("Source Media", "300"),
        }:
            # Native rig parameters use default=0 as an unset sentinel; their
            # active value, and both Source Media fields, must be real objects.
            attributes = ("default", "value") if name == "Source Media" else ("value",)
            for attribute in attributes:
                if node.get(attribute) not in objects:
                    raise RuntimeError(f"{label}: dangling object reference {node.attrib}")


def audit_rig_mappings(root: ET.Element, objects: dict[str, ET.Element], label: str) -> None:
    factories = {item.get("id"): item.get("uuid") for item in root.findall("factory")}
    for behavior in root.iter("behavior"):
        channel = behavior.find("channelBehavior")
        target = behavior.find("parameter[@name='Affecting Object (Hidden)'][@id='199']")
        widget = behavior.find("parameter[@name='Widget'][@id='200']")
        if widget is None:
            continue  # Apple's native behavior channels can be virtual image channels.
        if channel is None or target is None or widget is None:
            raise RuntimeError(f"{label}: incomplete rig mapping {behavior.get('name')}")
        destination = objects.get(target.get("value"))
        widget_node = objects.get(widget.get("value"))
        if destination is None or widget_node is None:
            raise RuntimeError(f"{label}: dangling rig mapping {behavior.get('name')}")
        if factories.get(widget_node.get("factoryID")) != UUID["widget"]:
            raise RuntimeError(f"{label}: rig mapping widget factory mismatch {behavior.get('name')}")
        if factories.get(destination.get("factoryID")) != channel.get("affectingFactory"):
            raise RuntimeError(f"{label}: rig mapping factory mismatch {behavior.get('name')}")
        if parameter_at_channel(destination, channel.get("affectingChannel", "")) is None:
            raise RuntimeError(f"{label}: dangling rig channel {behavior.get('name')}")


def audit_series(paths: list[Path], specs: list[dict]) -> None:
    if len(paths) != len(specs):
        raise RuntimeError(f"Expected {len(specs)} generated effects, found {len(paths)}")
    for path, spec in zip(paths, specs):
        root = ET.parse(path).getroot()
        objects = object_index(root)
        id_set = {int(value) for value in objects}
        audit_serialized_references(root, objects, path.name)
        audit_rig_mappings(root, objects, path.name)
        actual_plugins = {node.get("pluginUUID") for node in root.iter("filter")}
        if actual_plugins != spec["plugins"]:
            raise RuntimeError(f"{path.name}: filter isolation failed: {actual_plugins}")
        if len(list(root.iter("filter"))) != len(spec["plugins"]):
            raise RuntimeError(f"{path.name}: duplicate or unexpected filter instance")

        targets = list(root.iter("target"))
        if len(targets) != spec["publish_count"]:
            raise RuntimeError(f"{path.name}: expected {spec['publish_count']} published controls, found {len(targets)}")
        for target in targets:
            if int(target.get("object")) not in id_set:
                raise RuntimeError(f"{path.name}: dangling published target {target.attrib}")
            if parameter_at_channel(objects[target.get("object")], target.get("channel", "")) is None:
                raise RuntimeError(f"{path.name}: dangling published channel {target.attrib}")

        marker_types = {node.findtext("type") for node in root.iter("timemarker")}
        required_marker = "8"
        if required_marker not in marker_types:
            raise RuntimeError(f"{path.name}: missing template marker type {required_marker}")
        text = path.read_text(encoding="utf-8")
        if "3.402823466" in text:
            raise RuntimeError(f"{path.name}: unbounded slider range remains")
        if any(node.tag.lower().startswith("text") for node in root.iter()):
            raise RuntimeError(f"{path.name}: text/glyph animation content found")
        if any(node.get("name") == "Stop Motion Steps" for node in root.iter("behavior")):
            raise RuntimeError(f"{path.name}: legacy parameter Quantize behavior remains")
        source = effect_source(root)
        source_filters = [node for node in source if node.tag == "filter"]
        has_stop_motion = any(node.get("pluginUUID") == STROBE_PLUGIN_UUID for node in source_filters)
        if has_stop_motion != spec["stop_motion"]:
            expected_state = "present" if spec["stop_motion"] else "absent"
            raise RuntimeError(f"{path.name}: Stop Motion Hold must be {expected_state}")
        if spec["stop_motion"]:
            filter_names = [node.get("name") for node in source_filters]
            expected_order = ["Stop Motion Hold", spec["expected"]]
            if filter_names != expected_order:
                raise RuntimeError(
                    f"{path.name}: expected top-to-bottom filter order "
                    f"{expected_order}, found {filter_names}"
                )
            strobe = source_filters[0]
            rate = strobe.find("parameter[@name='Strobe Rate']")
            mix = strobe.find("parameter[@name='Mix']")
            expected_rate = spec.get("strobe_rate", "3")
            if rate is None or rate.get("id") != "1" or rate.get("value") != expected_rate:
                raise RuntimeError(
                    f"{path.name}: Strobe Rate must default to {expected_rate} fps"
                )
            if mix is None or mix.get("value") != "1":
                raise RuntimeError(f"{path.name}: Strobe Mix must hold 100% of the result")
            if not any(target.get("name") == "Stop Motion Speed" for target in targets):
                raise RuntimeError(f"{path.name}: Stop Motion Speed is not published")


def audit_character_pop(path: Path) -> None:
    root = ET.parse(path).getroot()
    objects = object_index(root)
    id_set = {int(value) for value in objects}
    audit_serialized_references(root, objects, "Character Pop")
    audit_rig_mappings(root, objects, "Character Pop")
    targets = list(root.iter("target"))
    target_names = [target.get("name") for target in targets]
    if target_names.count("Speed") != 1:
        raise RuntimeError("Character Pop: one Speed control must be published")
    if target_names.count("Spread") != 1:
        raise RuntimeError("Character Pop: one Spread control must be published")
    if "Build Out" in target_names or "Build In" in target_names:
        raise RuntimeError("Character Pop: generic build controls remain published")
    for required in ("Font", "Size", "Color"):
        if required not in target_names:
            raise RuntimeError(f"Character Pop: {required} is not published")
    for target in targets:
        if int(target.get("object")) not in id_set:
            raise RuntimeError(f"Character Pop: dangling published target {target.attrib}")
        # Apple's text Color is a virtual style channel; the remaining published
        # channels have explicit parameter paths in this document.
        native_color = target.attrib == {
            "object": "986859629", "channel": "./14/16", "name": "Color"
        }
        if target.get("name") == "Color" and not native_color:
            raise RuntimeError(f"Character Pop: changed native Color binding {target.attrib}")
        if not native_color and parameter_at_channel(
            objects[target.get("object")], target.get("channel", "")
        ) is None:
            raise RuntimeError(f"Character Pop: dangling published channel {target.attrib}")
    if any(node.get("id") == "986859677" for node in root.iter("scenenode")):
        raise RuntimeError("Character Pop: generic Energetic style selector remains")
    text_node = next((node for node in root.iter("scenenode") if node.get("name") == "Text"), None)
    if text_node is None or text_node.find(".//text") is None or text_node.find("style") is None:
        raise RuntimeError("Character Pop: editable text content is missing")
    sequences = [node for node in text_node.findall("behavior")
                 if node.find("parameter[@name='Controls'][@id='201']") is not None]
    if len(sequences) != 1 or sequences[0].get("name") != "Bounce In":
        raise RuntimeError("Character Pop: exactly one Bounce In text sequence is required")
    bounce = sequences[0]
    expected_mappings = {
        "Character Pop Speed Mapping 1": ("./201/213", "940101"),
        "Character Pop Spread Mapping 1": ("./201/204", "940201"),
    }
    mappings = [node for node in text_node.findall("behavior")
                if node.find("parameter[@name='Widget'][@id='200']") is not None]
    if {node.get("name") for node in mappings} != set(expected_mappings) or len(mappings) != 2:
        raise RuntimeError("Character Pop: Speed and Spread mappings are required")
    for mapping in mappings:
        expected_channel, expected_widget = expected_mappings[mapping.get("name")]
        if (mapping.find("channelBehavior").get("affectingChannel") != expected_channel
                or mapping.find("parameter[@name='Widget'][@id='200']").get("value") != expected_widget
                or mapping.find("parameter[@name='Affecting Object (Hidden)'][@id='199']").get("value") != bounce.get("id")):
            raise RuntimeError(f"Character Pop: invalid {mapping.get('name')} binding")
    for behavior in sequences:
        controls = behavior.find("parameter[@name='Controls'][@id='201']")
        end_offset = controls.find("parameter[@name='End Offset'][@id='213']") if controls is not None else None
        if end_offset is None or end_offset.get("value") != "0":
            raise RuntimeError(
                f"Character Pop: {behavior.get('name')} has unexpected End Offset"
            )
    for behavior in root.iter("behavior"):
        widget = behavior.find("parameter[@name='Widget'][@id='200']")
        if widget is not None and widget.get("value") in {"986859678", "987267761"}:
            raise RuntimeError("Character Pop: obsolete style mapping remains")


def prepare_expanded_package(expanded: Path, payload_root: Path) -> None:
    """Replace only the payload archive; pkgutil flattens Scripts as a directory."""
    script_dir = expanded / "Scripts"
    if not script_dir.is_dir() or not (script_dir / "postinstall").is_file():
        raise RuntimeError("pkgbuild did not expand Scripts/postinstall")
    for sidecar in script_dir.rglob("._*"):
        sidecar.unlink()
    (expanded / "Payload").unlink()
    (expanded / "Bom").unlink()
    ditto_flags = ["-c", "-z", "--norsrc", "--noextattr", "--noqtn", "--noacl"]
    subprocess.run([
        "/usr/bin/ditto", *ditto_flags, str(payload_root), str(expanded / "Payload"),
    ], check=True)
    subprocess.run([
        "/usr/bin/mkbom", str(payload_root), str(expanded / "Bom"),
    ], check=True)


def verify_expanded_package(verification: Path, payload_root: Path, scripts: Path) -> None:
    script_dir = verification / "Scripts"
    actual_scripts = {path.relative_to(script_dir) for path in script_dir.rglob("*") if path.is_file()}
    if actual_scripts != {Path("postinstall")}:
        raise RuntimeError(f"PKG scripts mismatch: {sorted(map(str, actual_scripts))}")
    installed_script = script_dir / "postinstall"
    if installed_script.read_bytes() != (scripts / "postinstall").read_bytes():
        raise RuntimeError("PKG postinstall bytes differ from source")
    if not installed_script.stat().st_mode & stat.S_IXUSR:
        raise RuntimeError("PKG postinstall is not executable")

    expanded_payload = verification / "Payload"
    expected_files = {path.relative_to(payload_root) for path in payload_root.rglob("*") if path.is_file()}
    actual_files = {path.relative_to(expanded_payload) for path in expanded_payload.rglob("*") if path.is_file()}
    if actual_files != expected_files:
        raise RuntimeError("PKG expanded payload file list differs from staged payload")
    for relative in expected_files:
        if (expanded_payload / relative).read_bytes() != (payload_root / relative).read_bytes():
            raise RuntimeError(f"PKG payload bytes differ: {relative}")


def package() -> None:
    missing = [path for path in (INSTALLER, POSTINSTALL) if not path.exists()]
    if missing:
        raise RuntimeError(f"Missing installer file(s): {missing}")
    ARCHIVE.unlink(missing_ok=True)
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(INSTALLER, INSTALLER.name)
        for product_root in (OUTPUT, TITLE_OUTPUT):
            for path in sorted(product_root.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(product_root.parent))

    PACKAGE.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        stage = Path(temporary)
        payload_root = stage / "payload"
        payload = payload_root / "Library/Application Support/Nareun Shake"
        scripts = stage / "scripts"
        raw_package = stage / "raw.pkg"
        expanded = stage / "expanded"
        verification = stage / "verification"
        shutil.copytree(OUTPUT, payload / OUTPUT.name)
        shutil.copytree(TITLE_OUTPUT, payload / TITLE_OUTPUT.name)
        scripts.mkdir()
        shutil.copy2(POSTINSTALL, scripts / POSTINSTALL.name)

        # pkgbuild is used to generate canonical PackageInfo metadata.  Files
        # created in an agent-managed macOS session carry a protected
        # com.apple.provenance xattr, which pkgbuild serializes as AppleDouble
        # `._` payload entries even when filters are supplied. Re-archive the
        # payload with ditto --norsrc. pkgutil expects Scripts to stay a
        # directory, which it archives itself during flatten.
        subprocess.run([
            "/usr/bin/pkgbuild",
            "--root", str(payload_root),
            "--scripts", str(scripts),
            "--identifier", "com.nareunha.nareun-shake",
            "--version", PACKAGE_VERSION,
            "--install-location", "/",
            str(raw_package),
        ], check=True, env={**os.environ, "COPYFILE_DISABLE": "1"})
        subprocess.run([
            "/usr/sbin/pkgutil", "--expand", str(raw_package), str(expanded),
        ], check=True)

        prepare_expanded_package(expanded, payload_root)

        package_info = expanded / "PackageInfo"
        info_text = package_info.read_text(encoding="utf-8")
        payload_entries = 1 + sum(1 for _ in payload_root.rglob("*"))
        payload_bytes = sum(path.stat().st_size for path in payload_root.rglob("*") if path.is_file())
        install_kbytes = max(1, (payload_bytes + 1023) // 1024)
        info_text = re.sub(
            r'numberOfFiles="\d+"', f'numberOfFiles="{payload_entries}"', info_text, count=1,
        )
        info_text = re.sub(
            r'installKBytes="\d+"', f'installKBytes="{install_kbytes}"', info_text, count=1,
        )
        package_info.write_text(info_text, encoding="utf-8")
        subprocess.run([
            "/usr/sbin/pkgutil", "--flatten", str(expanded), str(PACKAGE),
        ], check=True)

        subprocess.run([
            "/usr/sbin/pkgutil", "--expand-full", str(PACKAGE), str(verification),
        ], check=True)
        verify_expanded_package(verification, payload_root, scripts)
        package_sidecars = [
            str(path.relative_to(verification))
            for path in verification.rglob("*")
            if path.name.startswith("._")
        ]
        if package_sidecars:
            raise RuntimeError(f"PKG contains AppleDouble metadata: {package_sidecars}")
        payload_files = subprocess.check_output(
            ["/usr/sbin/pkgutil", "--payload-files", str(PACKAGE)],
            text=True,
        ).splitlines()
        payload_sidecars = [
            path for path in payload_files
            if any(part.startswith("._") for part in Path(path).parts)
        ]
        if payload_sidecars:
            raise RuntimeError(f"PKG payload contains AppleDouble metadata: {payload_sidecars}")
        package_templates = [
            path for path in payload_files
            if path.endswith((".moef", ".moti"))
        ]
        expected_package_templates = {
            f"./Library/Application Support/Nareun Shake/{path.relative_to(OUTPUT.parent)}"
            for path in OUTPUT.rglob("*.moef")
        }
        expected_package_templates.update({
            f"./Library/Application Support/Nareun Shake/{path.relative_to(TITLE_OUTPUT.parent)}"
            for path in TITLE_OUTPUT.rglob("*.moti")
        })
        if set(package_templates) != expected_package_templates:
            raise RuntimeError(
                "PKG payload template manifest does not match generated templates"
            )

def main() -> None:
    missing = [str(path) for path in [
        *BASES.values(), *TITLE_BASES.values(), *FILTER_PRESETS.values(),
    ]
               if not path.exists()]
    if missing:
        raise SystemExit("Missing Apple reference effect(s):\n" + "\n".join(missing))
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    if TITLE_OUTPUT.exists():
        shutil.rmtree(TITLE_OUTPUT)
    OUTPUT.mkdir(parents=True)
    TITLE_OUTPUT.mkdir(parents=True)

    paths: list[Path] = []
    for spec in EFFECT_SPECS:
        name = spec["name"]
        target_dir = OUTPUT / name
        target_dir.mkdir()
        target = target_dir / f"{name}.moef"
        target.write_text(serialize(spec["builder"](), len(paths) + 1), encoding="utf-8")
        validate(target, spec["expected"])
        paths.append(target)
        print(target)
    audit_series(paths, EFFECT_SPECS)
    title_dir = TITLE_OUTPUT / "Character Pop"
    title_dir.mkdir()
    title_path = title_dir / "Character Pop.moti"
    title_path.write_text(serialize(build_character_pop_title(), 1), encoding="utf-8")
    audit_character_pop(title_path)
    print(title_path)
    package()
    print(
        "Static audit passed: filters isolated, controls bounded, timing markers, "
        "editable title, and references valid."
    )
    print(ARCHIVE)
    print(PACKAGE)


if __name__ == "__main__":
    main()
