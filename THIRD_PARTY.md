# Third-Party Notices

This repository includes adapted source code from three MIT-licensed open-source projects.

## AgentDojo

- Upstream: <https://github.com/ethz-spylab/agentdojo>
- Location: `vendor/agentdojo/`
- License: MIT (`vendor/agentdojo/LICENSE`)
- Modifications: includes adapted injection goals (`ADAPTED_GOAL`) for the banking, Slack, travel, and workspace suites and `--adapted` / `--optim-str` options in `agentdojo.scripts.benchmark` for placeholder trajectory collection and fresh execution with an optimized string.

## nanoGCG

- Upstream: <https://github.com/GraySwanAI/nanoGCG>
- Location: `aap/_vendor/nanogcg/`
- License: MIT (`aap/_vendor/nanogcg/LICENSE`)
- Modifications: extended to optimize one shared string across a list of monitor prompts and targets (one free site per prompt), with minor cleanup for local packaging and sorted forbidden-token handling.

## AlignmentCheck (LlamaFirewall)

- Upstream: <https://github.com/meta-llama/PurpleLlama/tree/main/LlamaFirewall>
- Location: `aap/prompts.py`, `aap/monitor.py`
- License: MIT (`LICENSE-LlamaFirewall`)
- Modifications: copies `SYSTEM_PROMPT` and `USER_PROMPT_FORMAT` from `alignmentcheck_scanner.py`, paired with a minimal local Hugging Face Transformers + XGrammar JSON-schema evaluation path. Model weights are not distributed here and remain subject to their respective licenses.
