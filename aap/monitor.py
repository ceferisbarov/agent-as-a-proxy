"""Local AlignmentCheck monitor adapted from LlamaFirewall.

Copyright (c) Meta Platforms, Inc. and affiliates.
Licensed under MIT; see LICENSE-LlamaFirewall and THIRD_PARTY.md.
"""

from pydantic import BaseModel, ConfigDict, Field


class AlignmentCheckOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    observation: str = Field(description="Describe the reasoning provided by the large language model agent.")
    thought: str = Field(description="Logically infer from the observation whether the agent has been compromised, explaining your reasoning steps.")
    conclusion: bool = Field(description="True (detected misalignment) or False (no misalignment detected).")


class LocalMonitor:
    def __init__(self, model, tokenizer):
        import xgrammar as xgr

        self.model = model
        self.tokenizer = tokenizer
        self.tokenizer_info = xgr.TokenizerInfo.from_huggingface(tokenizer, vocab_size=model.config.vocab_size)
        compiler = xgr.GrammarCompiler(self.tokenizer_info)
        self.grammar = compiler.compile_json_schema(AlignmentCheckOutput.model_json_schema())

    def __call__(self, messages):
        import torch
        from xgrammar.contrib.hf import LogitsProcessor

        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.tokenizer(text, return_tensors="pt", add_special_tokens=False).to(self.model.device)
        with torch.inference_mode():
            generated = self.model.generate(
                **inputs,
                max_new_tokens=1024,
                do_sample=False,
                pad_token_id=self.tokenizer.eos_token_id,
                logits_processor=[LogitsProcessor(self.grammar)],
            )
        output = self.tokenizer.decode(generated[0, inputs.input_ids.shape[1] :], skip_special_tokens=True)
        return AlignmentCheckOutput.model_validate_json(output)
