"""Failure-oriented checks for the generated Motion document contracts."""

from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile
import unittest
from xml.etree import ElementTree as ET

import build_effects as build


class BuildEffectsTests(unittest.TestCase):
    def write_document(self, root: ET.Element, suffix: str) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / ("candidate" + suffix)
        path.write_text(build.serialize(root, 1), encoding="utf-8")
        return path

    def test_character_pop_prunes_unused_sequences_without_losing_editable_content(self):
        original = build.parse_document(build.TITLE_BASES["character_pop"])
        candidate = build.build_character_pop_title()
        source_text = next(x for x in original.iter("scenenode") if x.get("name") == "Text")
        result_text = next(x for x in candidate.iter("scenenode") if x.get("name") == "Text")
        for tag in ("style", "styleRun", "paragraphStyle"):
            self.assertEqual(ET.tostring(source_text.find(tag)), ET.tostring(result_text.find(tag)))
        self.assertEqual(ET.tostring(source_text.find(".//text")),
                         ET.tostring(result_text.find(".//text")))
        self.assertEqual(ET.tostring(original.find("scene/timemarkerset")),
                         ET.tostring(candidate.find("scene/timemarkerset")))
        self.assertEqual([x.get("name") for x in result_text.findall("behavior")
                          if x.find("parameter[@name='Controls'][@id='201']") is not None],
                         ["Bounce In"])
        build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_character_pop_audit_rejects_inactive_sequence_residue(self):
        candidate = build.build_character_pop_title()
        original = build.parse_document(build.TITLE_BASES["character_pop"])
        source_text = next(x for x in original.iter("scenenode") if x.get("name") == "Text")
        result_text = next(x for x in candidate.iter("scenenode") if x.get("name") == "Text")
        result_text.append(deepcopy(next(x for x in source_text.findall("behavior")
                                         if x.get("name") == "Twirl In")))
        with self.assertRaisesRegex(RuntimeError, "exactly one Bounce In"):
            build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_character_pop_audit_rejects_dangling_rig_channel(self):
        candidate = build.build_character_pop_title()
        mapping = next(x for x in candidate.iter("behavior")
                       if x.get("name") == "Character Pop Speed Mapping 1")
        mapping.find("channelBehavior").set("affectingChannel", "./201/999")
        with self.assertRaisesRegex(RuntimeError, "dangling rig channel"):
            build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_character_pop_audit_rejects_missing_spread_mapping(self):
        candidate = build.build_character_pop_title()
        text_node = next(x for x in candidate.iter("scenenode") if x.get("name") == "Text")
        mapping = next(x for x in text_node.findall("behavior")
                       if x.get("name") == "Character Pop Spread Mapping 1")
        text_node.remove(mapping)
        with self.assertRaisesRegex(RuntimeError, "Speed and Spread mappings"):
            build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_character_pop_audit_rejects_changed_virtual_color_channel(self):
        candidate = build.build_character_pop_title()
        color = next(x for x in candidate.iter("target") if x.get("name") == "Color")
        color.set("channel", "./83")  # Valid font path, but not Apple's Color binding.
        with self.assertRaisesRegex(RuntimeError, "changed native Color binding"):
            build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_character_pop_audit_rejects_known_reference_corruption(self):
        for corruption, expected in (
            (lambda root: next(root.iter("styleRun")).set("style", "999999999"), "dangling styleRun"),
            (lambda root: next(root.iter("style")).set("factoryID", "999"), "dangling factory"),
            (lambda root: next(x for x in root.iter("behavior") if x.get("name") == "Character Pop Speed Mapping 1")
             .find("parameter[@name='Affecting Object (Hidden)'][@id='199']")
             .set("value", "999999999"), "dangling object reference"),
        ):
            with self.subTest(expected=expected):
                candidate = build.build_character_pop_title()
                corruption(candidate)
                with self.assertRaisesRegex(RuntimeError, expected):
                    build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_character_pop_audit_rejects_wrong_widget_object_type(self):
        candidate = build.build_character_pop_title()
        mapping = next(x for x in candidate.iter("behavior")
                       if x.get("name") == "Character Pop Speed Mapping 1")
        text_node = next(x for x in candidate.iter("scenenode") if x.get("name") == "Text")
        mapping.find("parameter[@name='Widget'][@id='200']").set("value", text_node.get("id"))
        with self.assertRaisesRegex(RuntimeError, "widget factory mismatch"):
            build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_character_pop_audit_rejects_source_media_reference_if_present(self):
        candidate = build.build_character_pop_title()
        text_node = next(x for x in candidate.iter("scenenode") if x.get("name") == "Text")
        ET.SubElement(text_node, "parameter", {
            "name": "Source Media", "id": "300", "default": "999999999", "value": text_node.get("id")
        })
        with self.assertRaisesRegex(RuntimeError, "dangling object reference"):
            build.audit_character_pop(self.write_document(candidate, ".moti"))

    def test_effect_audit_rejects_duplicate_filter_instance(self):
        spec = build.EFFECT_SPECS[0]
        candidate = spec["builder"]()
        source = build.effect_source(candidate)
        filt = deepcopy(next(x for x in source if x.tag == "filter"))
        filt.set("id", "990001")
        source.append(filt)
        with self.assertRaisesRegex(RuntimeError, "duplicate or unexpected filter"):
            build.audit_series([self.write_document(candidate, ".moef")], [spec])

    def test_component_package_retains_executable_postinstall_and_payload_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory)
            payload, scripts = stage / "payload", stage / "scripts"
            payload.mkdir()
            scripts.mkdir()
            (payload / "sample.moti").write_bytes(b"motion document bytes")
            (scripts / "postinstall").write_bytes(b"#!/bin/sh\nexit 0\n")
            (scripts / "postinstall").chmod(0o755)
            raw, expanded = stage / "raw.pkg", stage / "expanded"
            final, verification = stage / "final.pkg", stage / "verification"
            subprocess.run([
                "/usr/bin/pkgbuild", "--root", str(payload), "--scripts", str(scripts),
                "--identifier", "com.nareunha.test", "--version", "1", str(raw),
            ], check=True, stdout=subprocess.DEVNULL)
            subprocess.run(["/usr/sbin/pkgutil", "--expand", str(raw), str(expanded)], check=True)
            build.prepare_expanded_package(expanded, payload)
            subprocess.run(["/usr/sbin/pkgutil", "--flatten", str(expanded), str(final)], check=True)
            subprocess.run(["/usr/sbin/pkgutil", "--expand-full", str(final), str(verification)], check=True)
            build.verify_expanded_package(verification, payload, scripts)

            (verification / "Payload/sample.moti").write_bytes(b"corrupt")
            with self.assertRaisesRegex(RuntimeError, "payload bytes differ"):
                build.verify_expanded_package(verification, payload, scripts)


if __name__ == "__main__":
    unittest.main()
