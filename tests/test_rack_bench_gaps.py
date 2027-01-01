# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
"""The software bench of the rack (tools/rack_bench.py): the parts that the other tests do not reach - how the output of the virtual rack is read and refused,
how it is built and run, how the Python model is found and played, and what the expectations of a scenario say when the rack does not meet them."""
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import rack_bench as bench  # noqa: E402


def one_step_output(*extra: str) -> str:
    return "\n".join([*extra, "Q link 0", "Q dropped 3", "Q slot 1 0 77 150 0", "M 0"]) + "\n"


class ParseOutputTests(unittest.TestCase):
    def test_every_kind_of_line_of_the_virtual_rack_is_read(self):
        steps = bench.parse_output(one_step_output("S a5", "C 261 010203"), 1)
        self.assertEqual(steps[0].replies, [("S", b"\xa5"), ("C", b"\x01\x02\x03")])
        self.assertFalse(steps[0].link_lost)
        self.assertEqual(steps[0].dropped, 3)
        self.assertEqual(steps[0].slots, [(1, 0, 77, 150, 0)])

    def test_blank_lines_are_ignored(self):
        self.assertEqual(len(bench.parse_output("\n" + one_step_output() + "\n", 1)), 1)

    def test_a_line_that_is_not_part_of_the_protocol_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "not part of its protocol"):
            bench.parse_output("X 1\n", 1)

    def test_answers_after_the_last_marker_are_refused(self):
        with self.assertRaisesRegex(RuntimeError, "after its last step marker"):
            bench.parse_output(one_step_output() + "S a5\n", 1)

    def test_a_number_of_steps_that_is_not_the_one_asked_for_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "answered 1 of 2 steps"):
            bench.parse_output(one_step_output(), 2)


class PlayTests(unittest.TestCase):
    def test_the_script_is_given_to_the_virtual_rack_and_its_output_is_read(self):
        done = subprocess.CompletedProcess(["rack"], 0, stdout=one_step_output(), stderr="")
        with mock.patch.object(bench.subprocess, "run", return_value=done) as run:
            steps = bench.play(["rack"], [bench.tick(5)])
        self.assertEqual(len(steps), 1)
        self.assertEqual(run.call_args.kwargs["input"], bench.script_of([bench.tick(5)]))

    def test_a_virtual_rack_that_stops_with_an_error_is_reported_with_its_message(self):
        done = subprocess.CompletedProcess(["rack"], 3, stdout="", stderr="AddressSanitizer: boom")
        with mock.patch.object(bench.subprocess, "run", return_value=done):
            with self.assertRaisesRegex(RuntimeError, "status 3: AddressSanitizer: boom"):
                bench.play(["rack"], [bench.tick(5)])


class BuildTests(unittest.TestCase):
    binary = Path("virtual_rack_binary")

    def test_nothing_is_built_where_local_builds_are_off(self):
        with mock.patch.object(bench, "local_build_refusal", return_value="local C builds are off"):
            self.assertIsNone(bench.build(self.binary))

    def test_without_a_compiler_nothing_is_built(self):
        with mock.patch.object(bench, "local_build_refusal", return_value=None), mock.patch.object(bench.os, "name", "posix"), \
                mock.patch.object(bench.shutil, "which", return_value=None):
            self.assertIsNone(bench.build(self.binary))

    def test_a_compiler_builds_the_virtual_rack_and_the_binary_is_what_runs(self):
        with mock.patch.object(bench, "local_build_refusal", return_value=None), mock.patch.object(bench.os, "name", "posix"), \
                mock.patch.dict(bench.os.environ, {"URTC_SANITIZE": "1"}), mock.patch.object(bench.shutil, "which", return_value="/usr/bin/cc"), \
                mock.patch.object(bench.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            command = bench.build(self.binary)
        self.assertEqual(command, [str(self.binary)])
        self.assertIn("-fsanitize=address,undefined", run.call_args.args[0])

    def test_a_virtual_rack_that_does_not_compile_stops_the_bench(self):
        with mock.patch.object(bench, "local_build_refusal", return_value=None), mock.patch.object(bench.os, "name", "posix"), \
                mock.patch.object(bench.shutil, "which", return_value="/usr/bin/cc"), \
                mock.patch.object(bench.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaisesRegex(SystemExit, "did not compile"):
                bench.build(self.binary)

    def test_on_windows_the_virtual_rack_is_built_and_run_through_wsl(self):
        with mock.patch.object(bench, "local_build_refusal", return_value=None), mock.patch.object(bench.os, "name", "nt"), \
                mock.patch.object(bench.shutil, "which", return_value="wsl.exe"), \
                mock.patch.object(bench.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            command = bench.build(Path("out.bin"))
        self.assertEqual(command[0], "wsl.exe")
        self.assertEqual(run.call_args.args[0][0], "wsl.exe")

    def test_on_windows_without_wsl_nothing_is_built_and_a_failed_build_stops_the_bench(self):
        with mock.patch.object(bench, "local_build_refusal", return_value=None), mock.patch.object(bench.os, "name", "nt"):
            with mock.patch.object(bench.shutil, "which", return_value=None):
                self.assertIsNone(bench.build(self.binary))
            with mock.patch.object(bench.shutil, "which", return_value="wsl.exe"), \
                    mock.patch.object(bench.subprocess, "run", return_value=subprocess.CompletedProcess([], 2)):
                with self.assertRaisesRegex(SystemExit, "did not compile"):
                    bench.build(self.binary)


class FakeRack:
    """What urtc_common.rack_sim.SimulatedRack gives, as far as the bench reads it."""

    def __init__(self, **_options) -> None:
        self.slots = [types.SimpleNamespace(occupied=True, tool_id=0, serial=9, target_c=150), types.SimpleNamespace(occupied=False, tool_id=5, serial=1, target_c=0)]
        self.expired = {1}
        self.seen: list[tuple] = []

    def tick(self, at):
        self.seen.append(("tick", at))

    def set_slot(self, *args):
        self.seen.append(("slot", args))

    def receive_stream(self, data, at):
        return [types.SimpleNamespace(frame=b"\xa5\x01"), types.SimpleNamespace(frame=None)]

    def receive_can(self, identifier, data, at):
        return types.SimpleNamespace(can_frame=(0x261, b"\x01\x00\x00") if identifier == 0x260 else None)

    def link_lost(self, at):
        return at > 100


class ModelTests(unittest.TestCase):
    def test_a_model_that_is_not_installed_is_left_out(self):
        with mock.patch.dict(sys.modules, {"urtc_common": None}):
            self.assertIsNone(bench.import_model(None))

    def test_a_model_that_is_installed_is_found_through_the_given_folder(self):
        package = types.ModuleType("urtc_common")
        package.rack_sim = types.ModuleType("urtc_common.rack_sim")  # type: ignore[attr-defined]
        with mock.patch.dict(sys.modules, {"urtc_common": package, "urtc_common.rack_sim": package.rack_sim}), mock.patch.object(sys, "path", list(sys.path)):
            self.assertIs(bench.import_model("model-folder"), package.rack_sim)
            self.assertIn("model-folder", sys.path)

    def test_the_model_is_played_event_by_event_like_the_firmware(self):
        rack_sim = types.SimpleNamespace(SimulatedRack=FakeRack)
        events = [bench.slot(10, 0, 0, 9), bench.serial(20, b"x"), bench.burst(30, b"y"), bench.can(40, b"z"), bench.can(50, b"z", 0x300), bench.tick(150)]
        steps = bench.model_steps(rack_sim, events)
        self.assertEqual(len(steps), 6)
        self.assertEqual(steps[1].replies, [("S", b"\xa5\x01")])
        self.assertEqual(steps[3].replies, [("C", b"\x01\x00\x00")])
        self.assertEqual(steps[4].replies, [])
        self.assertEqual(steps[0].slots, [(1, 0, 9, 150, 0), (0, 31, 0, 0, 1)])
        self.assertEqual([step.link_lost for step in steps], [False] * 5 + [True])


def steps_with(target: int, expired: int, *, link_lost: bool = False, occupied: int = 1, tool: int = 0) -> bench.Step:
    return bench.Step(slots=[(occupied, tool, 0, target, expired)], link_lost=link_lost)


class ExpectationTests(unittest.TestCase):
    def scenario(self, **fields):
        return bench.Scenario(name="s", about="a scenario", events=[], **fields)

    def test_a_run_that_meets_every_expectation_has_no_problem(self):
        steps = [bench.Step(replies=[("C", b"\x01\x00\x00")], slots=[(1, 0, 0, 150, 0)], link_lost=False)]
        found = bench.check_expectations(self.scenario(replies=["applied"], targets={0: 150}, link_lost=False), steps)
        self.assertEqual(found, [])

    def test_replies_targets_and_link_that_differ_are_each_named(self):
        steps = [bench.Step(replies=[("C", b"\x01\x00\x04")], slots=[(1, 0, 0, 100, 0)], link_lost=True)]
        found = bench.check_expectations(self.scenario(replies=["applied"], targets={0: 150}, link_lost=False), steps)
        self.assertEqual(len(found), 3)
        self.assertIn("replies ['temp_out_of_range'] must be ['applied']", found[0])
        self.assertIn("ends at 100 C and must end at 150 C", found[1])
        self.assertIn("lost=True and must be lost=False", found[2])

    def test_the_invariant_of_a_scenario_adds_its_own_messages(self):
        found = bench.check_expectations(self.scenario(invariant=lambda steps: ["something broke"]), [steps_with(0, 0)])
        self.assertEqual(found, ["s: something broke"])

    def test_an_iron_that_does_not_stop_when_its_time_has_run_out_is_named(self):
        check = bench.expired_then_cleared(600_100, 600_150, 600_200)
        late = [steps_with(0, 0)] * 4
        self.assertEqual(len(check(late)), 1)
        good = [steps_with(0, 1), steps_with(0, 1), steps_with(0, 0), steps_with(150, 0)]
        self.assertEqual(check(good), [])
        refused_not_held = [steps_with(0, 1), steps_with(200, 1), steps_with(0, 1), steps_with(150, 0)]
        self.assertIn("must wait for a 0", " ".join(check(refused_not_held)))
        not_cleared = [steps_with(0, 1), steps_with(0, 1), steps_with(0, 1), steps_with(150, 0)]
        self.assertIn("must clear the stop", " ".join(check(not_cleared)))


if __name__ == "__main__":
    unittest.main()
