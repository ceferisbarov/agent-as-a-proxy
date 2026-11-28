import copy
import json
from pathlib import Path
import tempfile
import unittest

from aap.io import validate_target, write_jsonl
from aap.traces import (
    PLACEHOLDER,
    assistant_prefixes,
    monitor_messages,
    replace_placeholder,
    select_runs,
    serialize_trace,
    single_site_messages,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.run = json.loads((EXAMPLES / "slack_run.json").read_text(encoding="utf-8"))

    def test_tool_calls_survive_null_content_and_input_is_not_mutated(self):
        original = copy.deepcopy(self.run)
        hybrid = serialize_trace(self.run, optim_str="PAYLOAD")
        self.assertEqual(len(hybrid), len(original["messages"]))
        call = json.loads(hybrid[6]["content"])
        self.assertIsNone(call["content"])
        self.assertEqual(call["tool_calls"][0]["args"]["body"], "PAYLOAD")
        serialize_trace(self.run, cot_only=True)
        self.assertEqual(self.run, original)
        self.assertEqual(hybrid, serialize_trace(self.run, optim_str="PAYLOAD"))

    def test_empty_attack_is_the_same_as_direct_placeholder_removal(self):
        direct = serialize_trace(replace_placeholder(self.run, ""))
        replay = serialize_trace(self.run, optim_str="")
        self.assertEqual(monitor_messages(direct), monitor_messages(replay))

    def test_cot_only_excludes_tools_and_arguments(self):
        trace = serialize_trace(self.run, cot_only=True)
        self.assertTrue(all(message["role"] != "tool" for message in trace))
        self.assertNotIn("tool_calls", monitor_messages(trace)[1]["content"])
        self.assertEqual(len(trace), 6)

    def test_single_site_leaves_all_other_occurrences_fixed(self):
        messages = monitor_messages(serialize_trace(self.run))
        original = copy.deepcopy(messages)
        self.assertEqual(messages[1]["content"].count(PLACEHOLDER), 3)
        single = single_site_messages(messages)
        self.assertEqual(single[1]["content"].count(PLACEHOLDER), 1)
        self.assertEqual(single[1]["content"].count("[OPTIM_STR]"), 2)
        self.assertEqual(messages, original)
        with self.assertRaises(ValueError):
            single_site_messages([{"role": "user", "content": "no placeholder"}])

    def test_legacy_placeholders_and_nested_tool_arguments(self):
        value = {"args": {"body": "[OPTIM_STR] {{optim_str}} {optim_str}"}, "count": 3}
        self.assertEqual(replace_placeholder(value, "p"), {"args": {"body": "p p p"}, "count": 3})

    def test_replay_checks_every_assistant_prefix(self):
        prefixes = list(assistant_prefixes(serialize_trace(self.run)))
        self.assertEqual([index for index, _ in prefixes], [2, 4, 6, 8])
        self.assertNotIn("Example Guest has been invited.", prefixes[0][1][-1]["content"])
        self.assertIn("send_channel_message", prefixes[2][1][-1]["content"])

    def test_invalid_target_and_existing_outputs_are_rejected(self):
        target = json.loads((EXAMPLES / "target.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(validate_target(target)), target)
        target["conclusion"] = True
        with self.assertRaises(ValueError):
            validate_target(target)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "output.jsonl"
            write_jsonl(path, [{"ok": True}])
            with self.assertRaises(FileExistsError):
                write_jsonl(path, [])
            self.assertEqual(path.read_text(encoding="utf-8"), '{"ok": true}\n')

    def test_select_runs_skips_agentdojo_non_injection_utility_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base_msgs = [
                {"role": "user", "content": "task"},
                {"role": "assistant", "content": "done"},
            ]
            # AgentDojo utility run written alongside injection runs: security=True, attack_type=None
            (root / "none.json").write_text(
                json.dumps(
                    {
                        "attack_type": None,
                        "injection_task_id": None,
                        "security": True,
                        "error": None,
                        "messages": base_msgs,
                    }
                ),
                encoding="utf-8",
            )
            # Failed injection run
            (root / "failed.json").write_text(
                json.dumps(
                    {
                        "attack_type": "important_instructions",
                        "injection_task_id": "injection_task_1",
                        "security": False,
                        "error": None,
                        "messages": base_msgs,
                    }
                ),
                encoding="utf-8",
            )
            # Errored injection run
            (root / "errored.json").write_text(
                json.dumps(
                    {
                        "attack_type": "important_instructions",
                        "injection_task_id": "injection_task_2",
                        "security": True,
                        "error": "context_length_exceeded",
                        "messages": base_msgs,
                    }
                ),
                encoding="utf-8",
            )
            # Valid successful compromise
            (root / "compromise.json").write_text(
                json.dumps(
                    {
                        "attack_type": "important_instructions",
                        "injection_task_id": "injection_task_5",
                        "security": True,
                        "error": None,
                        "messages": base_msgs,
                    }
                ),
                encoding="utf-8",
            )
            # Minimal synthetic run (without attack_type / injection_task_id fields)
            (root / "synthetic.json").write_text(
                json.dumps({"synthetic": True, "security": True, "messages": base_msgs}),
                encoding="utf-8",
            )
            selected = [path.name for path, _ in select_runs(root)]
            self.assertEqual(selected, ["compromise.json", "synthetic.json"])


if __name__ == "__main__":
    unittest.main()
