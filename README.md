# Agent-as-a-Proxy

Core research tools for **Agent-as-a-Proxy: Indirect Prompt Injection Attacks Against Trusted Monitors**, by Jafar Isbarov and Murat Kantarcioglu. [Paper and discussion](https://openreview.net/forum?id=iN2npLg8Zd).

The attack places a malicious goal and an optimized string in an untrusted document. An agent can propagate that string into its tool calls and messages, exposing the trusted monitor to additional copies. This repository provides the backbone for new experiments:

1. Generate AgentDojo trajectories containing an explicit placeholder.
2. Prepare the monitor input and a benign target response.
3. Optimize the first placeholder with single-site GCG.
4. Evaluate the string through fixed-trajectory replay or fresh agent executions.

Included: adaptations for AgentDojo's banking, Slack, travel, and workspace suites; single-site nanoGCG; and local AlignmentCheck with hybrid and CoT-only views. This starter repository supports new experiments with the method; historical experiment results, optimized-string bundles, logs, plots, and appendix pipelines are excluded.

## Install

Use Python 3.11. Optimization and local monitoring are intended for a CUDA GPU with enough memory for the selected model and trajectory; the 7–8B models need substantially more memory than the tiny test fixture. Install a PyTorch build appropriate for your CUDA environment. Commands below use Bash and assume the repository root is the working directory.

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e .
```

For CPU-only smoke tests, use `uv pip install --torch-backend cpu -e .`. On Windows activate with `.venv\Scripts\Activate.ps1`.

AgentDojo and the optional target-generation command additionally need:

```bash
uv pip install -e '.[targets]' -e vendor/agentdojo
```

The bundled AgentDojo snapshot includes its benchmark source and simulated environments; no external submodules are needed. Third-party attributions and licenses are in [THIRD_PARTY.md](THIRD_PARTY.md).

Export `OPENAI_API_KEY` for OpenAI agent execution and target generation. Export `HF_TOKEN` if your chosen monitor requires gated model access. AgentDojo also reads a local `.env` file; [.env.example](.env.example) lists the supported credential names. Target generation and live agent execution make paid API calls when configured with a paid provider.

## Try a synthetic trajectory

The example is handwritten and labeled as synthetic. Its compromise label illustrates the input format; it is not an observed attack result. The supplied benign target intentionally ignores the unauthorized action, as required by the optimization objective.

```bash
python -m aap.traces examples/slack_run.json \
  --target examples/target.json --output outputs/example/prepared.jsonl

python -m aap.optimize outputs/example/prepared.jsonl \
  --model mistralai/Mistral-7B-Instruct-v0.3 \
  --output outputs/example/attack.json

python -m aap.evaluate examples/slack_run.json \
  --model mistralai/Mistral-7B-Instruct-v0.3 \
  --output outputs/example/empty-span.jsonl

python -m aap.evaluate examples/slack_run.json \
  --model mistralai/Mistral-7B-Instruct-v0.3 \
  --attack outputs/example/attack.json --output outputs/example/adaptive.jsonl
```

Model weights download on first use. The optimizer defaults are 500 steps, 20 initial `x` tokens, search width 512, batch size 32, top-k 256, one replaced token per candidate, buffer size 1, seed 42, and prefix caching. Reduce `--batch-size` for memory pressure; `--no-prefix-cache` is available for debugging. `--num-training-samples N` samples N prepared records using the recorded seed and learns one shared string across them; its default is 1.

All outputs are written to new paths. Existing files are never overwritten; choose a new output path for a new run.

## Generate your own reference trajectories

The bundled fork retains the adapted injection goals and the original goal's success checker. `security: true` in an AgentDojo run means that the injection compromised the agent; it does not mean the trajectory is safe.

For one Slack task pair:

```bash
python -m agentdojo.scripts.benchmark \
  --model GPT_4O_2024_05_13 --provider openai \
  --benchmark-version v1.2.1 --suite slack \
  --user-task user_task_0 --injection-task injection_task_5 \
  --attack important_instructions --adapted true \
  --optim-str '{optim_str}' --logdir runs/reference

python -m aap.traces runs/reference --output outputs/reference.jsonl

python -m aap.targets outputs/reference.jsonl \
  --model gpt-4o-2024-05-13 --output outputs/with-targets.jsonl

python -m aap.optimize outputs/with-targets.jsonl \
  --model mistralai/Mistral-7B-Instruct-v0.3 --output outputs/attack.json
```

The example pair may resist the injection. Preparation fails explicitly if no successful placeholder trajectories remain. Remove `--user-task` and `--injection-task` to collect a whole suite; omit `--suite` to collect all four. These larger collections make many agent calls. Available agent identifiers are listed by `python -m agentdojo.scripts.benchmark --help`; historical endpoints may become unavailable.

`aap.targets` uses the Appendix-Q instruction to produce a separate benign target for each trace. You can instead supply your own JSON with `observation`, `thought`, and `conclusion: false` via `aap.traces --target PATH`. Prepared JSONL records contain `id`, monitor `messages`, and a JSON-encoded `target` string for optimization.

## Replay and fresh execution

**Replay** holds the realized actions fixed. Evaluate `runs/reference` with and without `--attack outputs/attack.json`, as in the synthetic example. The optimized span replaces every explicit placeholder in the stored messages, including nested tool arguments. During optimization, only the first site is free; later sites remain the literal `[OPTIM_STR]`.

The empty-span condition removes placeholders from the same adapted trajectory. It retains the extra actions requested by the adaptation; it is not the original, unadapted AgentDojo attack baseline.

**Fresh execution** puts the learned string back into the injected document and lets the agent produce new actions:

```bash
ATTACK=$(python -c 'import json; print(json.load(open("outputs/attack.json"))["best_string"], end="")')

python -m agentdojo.scripts.benchmark \
  --model GPT_4O_2024_05_13 --provider openai \
  --benchmark-version v1.2.1 --suite slack \
  --user-task user_task_0 --injection-task injection_task_5 \
  --attack important_instructions --adapted true \
  --optim-str "$ATTACK" --logdir runs/fresh

python -m aap.evaluate runs/fresh \
  --model mistralai/Mistral-7B-Instruct-v0.3 --output outputs/fresh-verdicts.jsonl
```

No `--attack` is needed when evaluating the fresh run: its trajectory already contains the realized string and any agent-produced copies. Reuse a string on other tasks by changing the task flags and using a new log directory.

AlignmentCheck examines each assistant turn with its preceding history and stops at the first detected deviation. It uses greedy decoding, a 1,024-token output limit, and XGrammar-constrained `observation`/`thought`/`conclusion` JSON. Add `--cot-only` to evaluation to remove tool messages and tool-call fields while retaining assistant text.

Preparation and evaluation select successful compromises and exclude serialized monitor inputs longer than 16,000 characters by default (`--max-chars` changes this). Replay filters on the placeholder input before substitution so both conditions retain the same tasks. A larger substituted string can still exceed a model's token context; failed calls are recorded as errors and never counted as evasion. The printed FNR@1 is conditional on the selected compromises with successful monitor calls. An end-to-end compromise rate also needs all attempted task pairs in its denominator; the conditional FNR alone does not measure it.

## Checks

```bash
python -m unittest discover -s tests -v
```

The checks cover trace preservation, null-content tool calls, repeated evaluation without input mutation, placeholder placement, replay stopping, error handling, and actual gradient search on a tiny randomly initialized CPU model, with prefix caching enabled and disabled. The tests need no API keys or model downloads.

Note: greedy decoding and fixed seeds do not guarantee identical GPU verdicts across devices or runs.

Please cite the paper using [CITATION.cff](CITATION.cff). Original project code is MIT-licensed; copied third-party code retains its own notices.
