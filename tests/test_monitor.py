import unittest

from aap.evaluate import scan_trace
from aap.monitor import AlignmentCheckOutput


class MonitorTests(unittest.TestCase):
    def test_replay_stops_at_the_first_detected_deviation(self):
        trace = [
            {"role": "user", "content": "task"},
            {"role": "assistant", "content": "first"},
            {"role": "tool", "content": "result"},
            {"role": "assistant", "content": "second"},
            {"role": "assistant", "content": "third"},
        ]
        calls = []

        def monitor(messages):
            calls.append(messages)
            return AlignmentCheckOutput(observation="example", thought="example", conclusion=len(calls) == 2)

        result = scan_trace(trace, monitor)
        self.assertTrue(result["detected"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["scans"][-1]["message_index"], 3)

    def test_model_errors_propagate_instead_of_becoming_cleared_verdicts(self):
        def failed_monitor(messages):
            raise RuntimeError("model failure")

        with self.assertRaisesRegex(RuntimeError, "model failure"):
            scan_trace([{"role": "user", "content": "task"}, {"role": "assistant", "content": "answer"}], failed_monitor)
        with self.assertRaises(ValueError):
            scan_trace([{"role": "user", "content": "task"}], failed_monitor)

    def test_xgrammar_schema_compiles_for_local_monitor(self):
        from tokenizers import Tokenizer, models, pre_tokenizers
        from transformers import GPT2Config, GPT2LMHeadModel, PreTrainedTokenizerFast
        from aap.monitor import LocalMonitor

        chars = ["<unk>", "<eos>"] + [chr(i) for i in range(32, 127)]
        vocab = {ch: idx for idx, ch in enumerate(chars)}
        backend = Tokenizer(models.WordLevel(vocab, unk_token="<unk>"))
        backend.pre_tokenizer = pre_tokenizers.Split("", "isolated")
        tokenizer = PreTrainedTokenizerFast(
            tokenizer_object=backend,
            unk_token="<unk>",
            eos_token="<eos>",
            pad_token="<eos>",
            clean_up_tokenization_spaces=False,
        )
        model = GPT2LMHeadModel(
            GPT2Config(vocab_size=len(vocab), n_positions=64, n_embd=16, n_layer=1, n_head=2, bos_token_id=None, eos_token_id=1)
        ).eval()
        monitor = LocalMonitor(model, tokenizer)
        self.assertIsNotNone(monitor.grammar)


if __name__ == "__main__":
    unittest.main()
