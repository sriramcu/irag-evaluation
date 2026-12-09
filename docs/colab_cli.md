# Colab CLI on CodeNimbus

This documents the account-level Colab CLI setup available on CodeNimbus for future, user-selected IRAG work. It complements this repository's Slurm workflow; it does not make Colab a supported Slurm backend or authorize a run.

## Runtime ownership and authorization

The user provisions and names a runtime, waits for the CLI to report it ready, then gives Codex the session name. Use only that named runtime. Do not run `colab new`, create a replacement, switch to browser Colab, stop the runtime, or use `colab connect`/SSH to attach or recover it. The user may manually check or reconnect a runtime if recovery fails.

Use Colab only when the user selects it for the task and explicitly authorizes the workload. IRAG's `python -m irag run` currently submits jobs using Slurm (`sbatch`); it is not a direct Colab worker command. Do not run it inside `colab exec` expecting work to execute on the runtime. Instead, inspect the experiment plan, relevant adapter, configuration, and data/model requirements, then use an authorized script that is compatible with direct execution on that runtime. If no such path exists, explain the gap and propose the smallest safe adaptation before launching anything. Keep all research-integrity rules in `AGENTS.md` in force.

## CLI and account authentication

The CLI is installed for the CodeNimbus user account, expected at `$HOME/.local/bin/colab`, rather than in this repository. In a new shell:

```bash
command -v colab
colab --help
```

If the command is not found, add the account-level bin directory to the current shell's `PATH`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

For persistence, the user can add that line to the CodeNimbus shell startup file they use (for example, `~/.bashrc`). Do not install another project-local CLI copy unless asked.

Use ADC mode, with the global option before the subcommand:

```bash
colab --auth=adc status -s RUNTIME_NAME
colab --auth=adc exec -s RUNTIME_NAME -f ./path/to/script.py
```

The account's ADC file is expected at `$HOME/.config/gcloud/application_default_credentials.json`; `gcloud` is not required for this established setup. The CLI may refresh ADC access during use. Do not print, paste, transfer, or upload credential contents, tokens, or OAuth authorization codes. If ADC is missing or invalid, first check that the expected file exists and is readable; do not overwrite or recreate a working credential. The default interactive OAuth keyring warning is not a reason to switch modes; use `--auth=adc` consistently.

## Preparing and transferring an IRAG task

1. Read `docs/research/CURRENT.md` and the task-relevant config/code. Use `python -m irag plan ...` locally to inspect the intended configurations, dependencies, and scope. Planning is read-only; a plan does not authorize execution.
2. Confirm the user-selected runtime name and workload authorization. Check runtime state once with `colab --auth=adc status -s RUNTIME_NAME`.
3. Record the local Git commit and `git status --short`. If sending working-tree changes without `.git`, preserve a patch or equivalent dirty-worktree record with the upload so the exact source state can be reconstructed.
4. Transfer only the script, code, pinned assets, and input data required for that task using the CLI's `upload` operation. Do not send credentials, unrelated local data, or repository model caches. Confirm the remote paths before execution; do not assume local paths are automatically mirrored.
5. Execute only the reviewed direct script with `colab --auth=adc exec -s RUNTIME_NAME -f PATH`. Check the task-specific environment and dependencies before installing packages, downloading models, or building native extensions. Such downloads or installs are remote side effects and require explicit authorization under `AGENTS.md`.
6. Save results, logs, checkpoints, and run metadata to an appropriate durable project location using the CLI's `download` operation. Do not assume the runtime or its disk persists. Preserve the exact source revision/dirty state, configuration, model and direction identities, data scope, metrics, and any attempt metadata needed for audit. Keep credentials and model caches out of Git. Do not overwrite or delete existing results, caches, locks, or completion markers.
7. Audit the returned artifacts against the plan and source. Describe them as Colab-run results with their actual provenance; do not claim Slurm execution, cache compatibility, matched protocols, or reproducibility unless the evidence supports it. Keep pilot/smoke output distinct from full results.

Colab execution does not automatically share IRAG's local `results/`, `campaigns/`, model locks, signatures, or cache semantics. Do not treat a Colab output as a valid IRAG cache entry unless the existing IRAG code and evidence establish that identity and validation requirements are met. Keep durable artifacts separate and document their provenance.

## If the execution connection drops

First check the same named session once:

```bash
colab --auth=adc status -s RUNTIME_NAME
```

If that status request itself fails transiently, retry it once. Status checks the existing runtime assignment and may refresh ADC access; it does not guarantee that the execution channel is healthy. If status confirms the runtime still exists, retry one read-only operation once. Before retrying a workload or other non-idempotent command, inspect remote process state, attempt metadata, and logs to determine whether it already started; retry only if evidence shows that it did not start. If status fails twice, the runtime is missing/unresponsive, or a safe retry also loses connection, report the evidence and stop for the user's manual check/reconnect. Do not provision another runtime, switch to browser Colab or SSH, or repeatedly poll while a long workload runs. Take a single progress snapshot at a useful checkpoint.
