"""Tests for vex.py, the OpenVEX document tool every project's releases and VEX Triage use."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("vex", Path(__file__).with_name("vex.py"))
vex = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vex)

DIGEST = "c" * 64
EMPTY = {
    "@context": "https://openvex.dev/ns/v0.2.0",
    "@id": "https://example.test/vex.json",
    "author": "Archestra",
    "timestamp": "2026-11-19T00:00:00Z",
    "version": 1,
    "statements": [],
}
NOT_AFFECTED = ["--status", "not_affected", "--justification", "vulnerable_code_not_in_execute_path",
                "--impact-statement", "The CLI that parses untrusted input is not shipped."]


class VexTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.document = Path(self.directory.name) / "vex.json"
        self.document.write_text(json.dumps(EMPTY))

    def tearDown(self):
        self.directory.cleanup()

    def run_main(self, *argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            vex.main([*argv, "--document", str(self.document)])
        return output.getvalue()

    def statements(self):
        return json.loads(self.document.read_text())["statements"]

    def test_a_new_status_replaces_the_old_one_for_the_images_it_names(self):
        self.run_main("set", "--vulnerability", "CVE-2026-1000", "--product", "platform", "--product", "agent-codex",
                      "--subcomponent", "pkg:npm/tar@6.2.0", "--status", "under_investigation")
        self.run_main("set", "--vulnerability", "CVE-2026-1000", "--product", "platform",
                      "--subcomponent", "pkg:npm/tar@6.2.0", *NOT_AFFECTED)
        statements = self.statements()
        by_image = {p["@id"]: s["status"] for s in statements for p in s["products"]}
        self.assertEqual(by_image, {"pkg:oci/platform": "not_affected", "pkg:oci/agent-codex": "under_investigation"})
        self.assertEqual(json.loads(self.document.read_text())["version"], 3)
        not_affected = next(s for s in statements if s["status"] == "not_affected")
        self.assertEqual(not_affected["products"][0]["subcomponents"], [{"@id": "pkg:npm/tar@6.2.0"}])
        self.assertEqual(not_affected["impact_statement"], "The CLI that parses untrusted input is not shipped.")

    def test_packages_of_one_image_keep_their_own_status_for_the_same_vulnerability(self):
        # The flaw is in libssl; libcrypto ships none of its code.
        self.run_main("set", "--vulnerability", "CVE-2026-1005", "--product", "platform",
                      "--subcomponent", "pkg:apk/alpine/libcrypto3@3.5.9-r0", "--subcomponent", "pkg:apk/alpine/libssl3@3.5.9-r0",
                      "--status", "fixed")
        self.run_main("set", "--vulnerability", "CVE-2026-1005", "--product", "platform",
                      "--subcomponent", "pkg:apk/alpine/libcrypto3@3.5.9-r0", "--status", "not_affected",
                      "--justification", "vulnerable_code_not_present", "--impact-statement", "The QUIC code is in libssl.")
        by_package = {c["@id"]: s["status"] for s in self.statements() for p in s["products"] for c in p["subcomponents"]}
        self.assertEqual(by_package, {"pkg:apk/alpine/libssl3@3.5.9-r0": "fixed",
                                      "pkg:apk/alpine/libcrypto3@3.5.9-r0": "not_affected"})
        # A statement about every package of the image replaces both.
        self.run_main("set", "--vulnerability", "CVE-2026-1005", "--product", "platform", "--status", "fixed")
        self.assertEqual([(s["status"], s["products"]) for s in self.statements()], [("fixed", [{"@id": "pkg:oci/platform"}])])

    def test_a_statement_without_its_reasons_is_refused_and_nothing_is_written(self):
        before = self.document.read_text()
        for argv in [
            ["--status", "not_affected", "--justification", "component_not_present"],  # no impact statement
            ["--status", "not_affected", "--impact-statement", "We think so."],  # no justification
            ["--status", "affected"],  # no action statement
            ["--status", "fixed", "--justification", "component_not_present"],  # justification is for not_affected
        ]:
            with self.subTest(argv=argv), self.assertRaises(vex.Invalid):
                self.run_main("set", "--vulnerability", "CVE-2026-1001", "--product", "platform", *argv)
        with self.assertRaises(vex.Invalid):
            self.run_main("set", "--vulnerability", "not-a-cve", "--product", "platform", "--status", "fixed")
        self.assertEqual(self.document.read_text(), before)

    def test_a_document_with_two_statuses_for_one_image_and_package_is_invalid(self):
        statement = {"vulnerability": {"name": "CVE-2026-1002"}, "products": [{"@id": "pkg:oci/platform"}],
                     "status": "fixed", "timestamp": "2026-11-19T00:00:00Z"}
        self.document.write_text(json.dumps({**EMPTY, "statements": [statement, {**statement, "status": "affected",
                                                                                   "action_statement": "Upgrade."}]}))
        with self.assertRaisesRegex(vex.Invalid, "keep one status"):
            self.run_main("validate")

    def test_render_pins_the_image_statements_to_its_digest(self):
        self.run_main("set", "--vulnerability", "CVE-2026-1003", "--product", "platform",
                      "--subcomponent", "pkg:golang/golang.org/x/net@v0.30.0", *NOT_AFFECTED)
        self.run_main("set", "--vulnerability", "CVE-2026-1004", "--product", "agent-codex", "--status", "fixed")
        rendered = json.loads(self.run_main("render", "--image", f"docker.io/archestra/platform:1.4.35@sha256:{DIGEST}"))
        purl = f"pkg:oci/platform@sha256%3A{DIGEST}?repository_url=docker.io/archestra/platform"
        self.assertEqual([s["vulnerability"]["name"] for s in rendered["statements"]], ["CVE-2026-1003"])
        # The image with the package inside it, and the package on its own, which Docker Scout matches.
        self.assertEqual(rendered["statements"][0]["products"], [{
            "@id": purl, "identifiers": {"purl": purl}, "hashes": {"sha-256": DIGEST},
            "subcomponents": [{"@id": "pkg:golang/golang.org/x/net@v0.30.0"}],
        }, {"@id": "pkg:golang/golang.org/x/net@v0.30.0"}])
        with self.assertRaises(vex.Invalid):
            self.run_main("render", "--image", "docker.io/archestra/platform:latest")

    def test_set_records_package_urls_without_arch_and_distro(self):
        # An amd64 scan's package URL: the statement must also cover the arm64 image and the next point release.
        self.run_main("set", "--vulnerability", "CVE-2026-1005", "--product", "platform", "--subcomponent",
                      "pkg:deb/debian/libssl3t64@3.5.9-1~deb13u1?arch=amd64&distro=debian-13.8&upstream=openssl",
                      "--subcomponent",
                      "pkg:deb/debian/libssl3t64@3.5.9-1~deb13u1?arch=arm64&distro=debian-13.7&upstream=openssl",
                      "--subcomponent", "pkg:apk/alpine/libssl3@3.5.9-r3?arch=x86_64&distro=alpine-3.23.8", *NOT_AFFECTED)
        self.assertEqual(self.statements()[0]["products"][0]["subcomponents"], [
            {"@id": "pkg:deb/debian/libssl3t64@3.5.9-1~deb13u1?upstream=openssl"},
            {"@id": "pkg:apk/alpine/libssl3@3.5.9-r3"},
        ])

    def test_a_new_status_replaces_one_recorded_with_scan_qualifiers(self):
        old = {"vulnerability": {"name": "CVE-2026-1006"}, "status": "under_investigation",
               "timestamp": "2026-11-19T00:00:00Z", "products": [{"@id": "pkg:oci/platform", "subcomponents": [
                   {"@id": "pkg:deb/debian/curl@8.14.1-2?arch=amd64&distro=debian-13.7"}]}]}
        self.document.write_text(json.dumps({**EMPTY, "statements": [old]}))
        self.run_main("set", "--vulnerability", "CVE-2026-1006", "--product", "platform",
                      "--subcomponent", "pkg:deb/debian/curl@8.14.1-2?arch=arm64&distro=debian-13.8", *NOT_AFFECTED)
        self.assertEqual([(s["status"], s["products"][0]["subcomponents"]) for s in self.statements()],
                         [("not_affected", [{"@id": "pkg:deb/debian/curl@8.14.1-2"}])])

    def test_normalize_rewrites_package_urls_and_the_newer_statement_keeps_a_package_named_twice(self):
        def statement(distro, time, status):
            return {"vulnerability": {"name": "CVE-2026-1007"}, "status": status, "timestamp": time,
                    "products": [{"@id": "pkg:oci/platform", "subcomponents": [
                        {"@id": f"pkg:deb/debian/curl@8.14.1-2?arch=amd64&distro={distro}"},
                        {"@id": f"pkg:deb/debian/libcurl4t64@8.14.1-2?arch=amd64&distro={distro}"}]}]}
        newer = statement("debian-13.8", "2026-11-30T00:00:00Z", "fixed")
        newer["products"][0]["subcomponents"].pop()
        self.document.write_text(json.dumps({**EMPTY, "statements": [
            statement("debian-13.7", "2026-11-20T00:00:00Z", "under_investigation"), newer]}))
        self.assertIn("version 2", self.run_main("normalize"))
        self.assertEqual([(s["status"], s["products"]) for s in self.statements()], [
            ("under_investigation", [{"@id": "pkg:oci/platform", "subcomponents": [
                {"@id": "pkg:deb/debian/libcurl4t64@8.14.1-2"}]}]),
            ("fixed", [{"@id": "pkg:oci/platform", "subcomponents": [{"@id": "pkg:deb/debian/curl@8.14.1-2"}]}]),
        ])
        self.assertIn("already", self.run_main("normalize"))
        self.assertEqual(json.loads(self.document.read_text())["version"], 2)

    def test_render_prints_package_urls_without_arch_and_distro_whatever_the_document_holds(self):
        purl = "pkg:deb/debian/curl@8.14.1-2"
        self.document.write_text(json.dumps({**EMPTY, "statements": [{
            "vulnerability": {"name": "CVE-2026-1008"}, "status": "fixed", "timestamp": "2026-11-19T00:00:00Z",
            "products": [{"@id": "pkg:oci/platform", "subcomponents": [
                {"@id": f"{purl}?arch=amd64&distro=debian-13.7"}, {"@id": f"{purl}?arch=amd64&distro=debian-13.8"}]}]}]}))
        rendered = json.loads(self.run_main("render", "--image", f"docker.io/archestra/platform@sha256:{DIGEST}"))
        self.assertEqual([p["@id"] for p in rendered["statements"][0]["products"][1:]], [purl])
        self.assertEqual(rendered["statements"][0]["products"][0]["subcomponents"], [{"@id": purl}])


if __name__ == "__main__":
    unittest.main()
