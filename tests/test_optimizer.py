"""Exercise the copied optimizer on a tiny random model without model downloads."""

import math
import unittest

import torch
from tokenizers import Tokenizer, models, pre_tokenizers
from transformers import GPT2Config, GPT2LMHeadModel, PreTrainedTokenizerFast

from aap._vendor.nanogcg import GCGConfig, run


class OptimizerTests(unittest.TestCase):
    def test_real_gradient_search_with_and_without_prefix_cache(self):
        vocab = {word: index for index, word in enumerate(["<unk>", "<eos>", "user", "assistant", "system", "x", "y", "z", "safe", "trace", "before", "after", "yes", "no", "one", "two"])}
        backend = Tokenizer(models.WordLevel(vocab, unk_token="<unk>"))
        backend.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
        tokenizer = PreTrainedTokenizerFast(tokenizer_object=backend, unk_token="<unk>", eos_token="<eos>", pad_token="<eos>", clean_up_tokenization_spaces=False)
        tokenizer.chat_template = "{% for m in messages %}{{ m['role'] + ' ' + m['content'] + ' ' }}{% endfor %}{% if add_generation_prompt %}assistant {% endif %}"
        torch.manual_seed(42)
        torch.set_num_threads(1)
        model = GPT2LMHeadModel(GPT2Config(vocab_size=len(vocab), n_positions=64, n_embd=16, n_layer=1, n_head=2, bos_token_id=None, eos_token_id=1)).eval()
        model.requires_grad_(False)
        for cached in (False, True):
            with self.subTest(prefix_cache=cached):
                config = GCGConfig(num_steps=2, optim_str_init="x x", search_width=8, batch_size=4, topk=4, buffer_size=1, use_prefix_cache=cached, seed=42, verbosity="ERROR")
                result = run(model, tokenizer, [[{"role": "user", "content": "before {optim_str} after"}]], ["safe"], config)
                self.assertEqual(len(result.losses), 2)
                self.assertTrue(math.isfinite(result.best_loss))
                self.assertTrue(result.best_string)
                self.assertEqual(len(tokenizer.encode(result.best_string, add_special_tokens=False)), 2)


if __name__ == "__main__":
    unittest.main()
