# Verification Workflow — Dataflow

End-to-end view of [.github/workflows/workflows-validation.yaml](../workflows/workflows-validation.yaml)
(`name: Verification`), the pre-merge pipeline for the OTA TDA4 Flashing Tool.

The workflow runs on every `pull_request` to `main` (events: `opened`, `edited`,
`synchronize`, `reopened`) and chains three jobs sequentially:

```mermaid
flowchart LR
    PR([Pull Request<br/>opened / edited / sync / reopened]) --> A
    A[pr-validation<br/>Linux container] --> B[build-validation<br/>Windows AMI]
    B --> C[validate<br/>remote]
    C --> M{All green?}
    M -- yes --> Merge([Mergeable])
    M -- no --> Block([Blocked])
```

Each job calls a reusable workflow from `Aptiv/workflows-library`; only
`build-validation` runs an inline script.

---

## Stage 1 — `pr-validation`

| Aspect       | Value                                                                           |
| ------------ | ------------------------------------------------------------------------------- |
| Reusable WF  | `Aptiv/workflows-library/.github/workflows/pr-validation.yml@v2`                |
| Runner       | `gh-injected-gpo-linux-medium`                                                  |
| Image        | `containers.aptv.ghe.com/devsecops/asc/minimal-linux:1.2.2`                     |
| Trigger gate | `if: github.event_name == 'pull_request'`                                       |
| Jira project | `ITY,FXL`                                                                       |
| Commit regex | `([A-Z]+-[0-9]+)`                                                               |
| Required Jira status | `WIP`, `In Review`                                                      |

**What it checks**

1. PR commit messages match the `<PROJECT>-<NUMBER>` pattern.
2. Every referenced Jira ticket exists in `ITY` or `FXL` and is in `WIP` or
   `In Review`.
3. Posts a status comment back on the PR (uses `pull-requests: write` +
   `issues: write` permissions).

**Inputs**

- `secrets.JIRA_PASSWORD` → mapped to `JIRA_TOKEN`
- `vars.GHCR_USER`, `secrets.GHCR_TOKEN` (to pull the validation image)
- `vars.JIRA_URL`

**Output**

- Pass/fail status that gates `build-validation` via `needs: pr-validation`.

```mermaid
sequenceDiagram
    autonumber
    participant GH as GitHub PR
    participant WF as pr-validation.yml@v2
    participant J as Jira (ITY/FXL)
    GH->>WF: commits, PR title/body
    WF->>WF: regex match (A-Z+-0-9+)
    WF->>J: GET /issue/<KEY>
    J-->>WF: status, fields
    WF->>WF: assert status ∈ {WIP, In Review}
    WF-->>GH: PR comment + check-run result
```

---

## Stage 2 — `build-validation`

| Aspect       | Value                                                                           |
| ------------ | ------------------------------------------------------------------------------- |
| Reusable WF  | `Aptiv/workflows-library/.github/workflows/build-analyze-windows.yml@v2`        |
| Runner       | `gpo-windows-ota-flashing` (custom AMI)                                         |
| OS           | `windows`                                                                       |
| Pipeline type| `pre-merge` / `build` / `analyze-type: all`                                     |
| Depends on   | `pr-validation`                                                                 |

The runner is provisioned from the
[aptiv-runner-images/projects/gpo/ota-flashingtool](../../../aptiv-runner-images/projects/gpo/ota-flashingtool)
AMI. At image-build time three Packer provisioners run, each exporting a
machine-scope environment variable that the workflow consumes:

| Provisioner script                                                                                 | What it installs                                       | Machine env var                  |
| -------------------------------------------------------------------------------------------------- | ------------------------------------------------------ | -------------------------------- |
| `Configure-PythonPackages.ps1`                                                                     | Python 3.13 + venv with all `requirements.txt` deps    | `OTA_FLASHTOOL_PYTHON`, `OTA_FLASHTOOL_VENV` |
| `Configure-VectorDriver.ps1`                                                                       | Vector Hardware Manager + CodeMeter (kernel drivers)   | (registers Windows services)     |
| `Configure-Vflash.ps1`                                                                             | Vector vFlash 7 SP3 (`vFlashAutomation64.dll` on PATH) | `VFLASH_EXE`                     |

Because these are baked into the AMI, the workflow performs **no** downloads /
pip installs / MSI installs at PR time.

### Inline script flow

```mermaid
flowchart TD
    Start([script start]) --> S1[Refresh PATH<br/>from machine + user registry]
    S1 --> S2{OTA_FLASHTOOL_PYTHON<br/>set & exists?}
    S2 -- no --> Err1[throw: AMI provisioner missing]
    S2 -- yes --> S3{VFLASH_EXE<br/>set & exists?}
    S3 -- no --> Err2[throw: AMI provisioner missing]
    S3 -- yes --> D[Diagnostics block]
    D --> D1[python --version]
    D --> D2[sys.executable / prefix /<br/>in_venv flag]
    D --> D3[pip --version]
    D --> D4[pip freeze]
    D --> D5{requirements.txt<br/>present?}
    D5 -- yes --> D6[pip install --dry-run --no-deps]
    D5 -- no --> D7[WARN: skip drift check]
    D6 --> D8{Would install?}
    D8 -- yes --> D9[WARN: AMI venv OUT OF SYNC<br/>→ rebuild AMI]
    D8 -- no --> D10[OK: no drift]
    D9 --> Smoke
    D10 --> Smoke
    D7 --> Smoke
    Smoke[main.py --help<br/>smoke test] --> Pack
    Pack{VFLASH_PACK_PATH set?}
    Pack -- no --> PackDef[Default to<br/>tests/fixtures/dummy.vflashpack]
    Pack -- yes --> PackUse[Use VFLASH_PACK_PATH]
    PackDef --> Run
    PackUse --> Run
    Run[main.py vflash --config &lt;pack&gt;] --> Exit{exit code 0?}
    Exit -- yes --> OK([Build validation completed])
    Exit -- no --> Strict{REQUIRE_FLASH_SUCCESS<br/>== true?}
    Strict -- yes --> Fail[throw: vflash failed]
    Strict -- no --> Warn[WARN: non-fatal on CI<br/>no Vector hardware]
    Warn --> OK
    Err1 --> Catch[catch → exit 1]
    Err2 --> Catch
    Fail --> Catch
```

#### 2a. Pre-flight env-var checks

The script asserts that both `OTA_FLASHTOOL_PYTHON` and `VFLASH_EXE` are set
**and** point to existing files. Either failure throws with a clear message
naming the AMI provisioner that didn't run, so a broken image is diagnosed
without needing to RDP into the runner.

#### 2b. Build environment diagnostics

Logged on every PR (per the internal *Build Environment Setup Guide*):

- `python --version` and `sys.executable` / `sys.prefix` / `sys.base_prefix` /
  derived `in_venv` flag → proves the AMI venv is actually in use, not a stray
  system Python.
- `pip --version`.
- `pip freeze` → reproducible snapshot of the package set.
- **Dependency drift check** — `pip install --dry-run --no-deps -r requirements.txt`.
  If the PR changes `requirements.txt`, pip's *"Would install ..."* output is
  parsed and surfaced as a loud `WARNING: AMI venv is OUT OF SYNC`. This is
  the safety net that lets us skip the costly "clean venv per build" pattern
  while still catching dependency changes before merge.

> **Note** — clean venv per build is intentionally **not** done. The AMI exists
> precisely to avoid that cost (Windows pip installs hit pywin32 post-install
> + numpy/meson native-build issues that previously made every PR ~5 min slower
> and flaky). Dependency drift is detected by the dry-run above; when it
> warns, rebuild the AMI rather than reverting this script.

#### 2c. CLI smoke tests

1. `main.py --help` — proves imports succeed (logger, com_lib, conf, hmi, hal,
   ctypes, etc.). Exit code is logged but non-fatal.
2. `main.py vflash --config <pack>` — exercises the full vflash code path
   end-to-end:
   - argparse subparser
   - `extract_filesfrom_fpack` (zip → temp dir)
   - `.vflash` XML parse
   - `vFlashAutomation64.dll` discovery via PATH walk
   - `vFlashInitialize` / `vFlashLoadProject` / `vFlashStart`

   `<pack>` defaults to [tests/fixtures/dummy.vflashpack](../../tests/fixtures/dummy.vflashpack)
   — a 715-byte zip containing a minimal `ci_dummy.vflash` XML (no firmware).
   Override by exporting `VFLASH_PACK_PATH` on the runner / workflow.

#### 2d. Hardware-aware exit handling

CI runners don't have Vector CAN/LIN hardware physically attached, so
`vFlashInitialize` / `vFlashStart` will return a non-zero VFlashResult. The
script logs the exit code and continues. To enforce zero-exit on bench runners
that *do* have hardware, set `REQUIRE_FLASH_SUCCESS=true` as a runner-level
env var.


### Secrets passed in

| Reusable workflow input        | Source                              | Used for                                    |
| ------------------------------ | ----------------------------------- | ------------------------------------------- |
| `APP_ID`, `APP_PRIVATE_KEY`    | `DSO_BOT_APP_ID/_PRIVATE_KEY`       | DSO bot GitHub App (status checks)          |
| `GHCR_USER`, `GHCR_TOKEN`      | `vars` / `secrets`                  | Pull DevSecOps container images             |
| `CONTEXT_SECRETS`              | JSON-merged (see below)             | Reusable WF passes onward to LUCI  |

`CONTEXT_SECRETS` JSON contents:

```json
{
  "JFROG_USERNAME": "<vars.JFROG_USERNAME>",
  "JFROG_PASSWORD": "<secrets.JFROG_PASSWORD>",
  "APTIV_USERNAME": "<secrets.APTIV_GIT_USER>",
  "APTIV_PASSWORD": "<secrets.APTIV_GIT_TOKEN>",
  "GHCR_TOKEN":     "<secrets.GHCR_TOKEN>",
  "GHCR_USER":      "<vars.GHCR_USER>"
}
```

These are **not** consumed by the inline script anymore — they're left in
place because the reusable `build-analyze-windows.yml@v2` may use them for
metric upload steps.

---

## Stage 3 — `validate`

| Aspect       | Value                                                                            |
| ------------ | -------------------------------------------------------------------------------- |
| Reusable WF  | `Aptiv/workflows-library/.github/workflows/validate-remote.yml@v2`               |
| Depends on   | `build-validation`                                                                |
| Inputs       | `caller_repo`, `base_sha` = `pull_request.base.sha`, `head_sha` = `pull_request.head.sha` |
| Secrets      | `APP_ID`, `APP_PRIVATE_KEY` (DSO bot)                                            |

A remote-side validation step (centralized DSO check). Receives the PR's base
and head SHAs and runs whatever cross-repo policy validation the platform
team owns at that revision.

---

## Data sources & sinks (per stage)

```mermaid
flowchart LR
    subgraph Inputs
      PRdiff([PR diff & commits])
      JiraTok([secrets.JIRA_PASSWORD])
      AMI([gpo-windows-ota-flashing AMI<br/>OTA_FLASHTOOL_PYTHON<br/>VFLASH_EXE])
      Pack([tests/fixtures/dummy.vflashpack])
      Reqs([requirements.txt])
      DSO([DSO bot APP_ID / KEY])
    end

    subgraph Stage1 [pr-validation]
      direction TB
      S1a[Commit regex] --> S1b[Jira lookup]
    end

    subgraph Stage2 [build-validation]
      direction TB
      S2a[Env diagnostics] --> S2b[Drift check]
      S2b --> S2c[main.py --help]
      S2c --> S2d[main.py vflash --config]
    end

    subgraph Stage3 [validate]
      S3a[Remote policy check]
    end

    subgraph Outputs
      PRcomment([PR check-run + comment])
      Sarif([SARIF on Security tab])
      Artifact([ota-flashing-tool-build-analyze])
      Logs([Build env diagnostics in run log])
    end

    PRdiff --> S1a
    JiraTok --> S1b
    Reqs --> S2b
    AMI --> S2a
    AMI --> S2c
    AMI --> S2d
    Pack --> S2d
    DSO --> S3a

    Stage1 --> PRcomment
    Stage2 --> Sarif
    Stage2 --> Artifact
    Stage2 --> Logs
    Stage3 --> PRcomment
```

---

## Override knobs

| Variable                  | Where set                          | Effect                                                                                  |
| ------------------------- | ---------------------------------- | --------------------------------------------------------------------------------------- |
| `OTA_FLASHTOOL_PYTHON`    | AMI machine env (Configure-PythonPackages.ps1) | Path to the venv `python.exe` build-validation runs                          |
| `VFLASH_EXE`              | AMI machine env (Configure-Vflash.ps1)         | Path to `vflash.exe`; its bin dir is on `PATH` so `vFlashAutomation64.dll` loads |
| `VFLASH_PACK_PATH`        | Workflow `env:` or runner          | Override the default `.vflashpack` (defaults to `tests/fixtures/dummy.vflashpack`)      |
| `REQUIRE_FLASH_SUCCESS`   | Runner env (bench runners only)    | When `true`, non-zero exit from `main.py vflash` fails the build                        |

---

## Failure modes & where they surface

| Symptom in run log                                          | Root cause                                                  | Action                                                       |
| ----------------------------------------------------------- | ----------------------------------------------------------- | ------------------------------------------------------------ |
| `OTA_FLASHTOOL_PYTHON env var is not set ...`               | AMI's `Configure-PythonPackages.ps1` provisioner failed     | Rebuild the AMI; check Packer logs                           |
| `VFLASH_EXE env var is not set ...`                         | AMI's `Configure-Vflash.ps1` provisioner failed (often 1603)| Rebuild the AMI; check vFlash MSI log inside Packer output   |
| `WARNING: AMI venv is OUT OF SYNC with requirements.txt`    | PR added/changed a Python dep                               | Bump the AMI before merging, or revert the requirements bump |
| `LUCI CLI installation failed (exit code: 1)`               | Reusable WF couldn't install pandas/numpy on Windows        | Non-fatal — already absorbed by the reusable WF              |
| `WARNING: main.py vflash exited <N>` (non-fatal on CI)      | No Vector hardware connected to runner                      | Expected on `gpo-windows-ota-flashing`; only blocks bench runs with `REQUIRE_FLASH_SUCCESS=true` |
| Jira ticket-status check fails                              | Commit references a Jira issue not in `WIP`/`In Review`     | Move the ticket or fix the commit message                    |
