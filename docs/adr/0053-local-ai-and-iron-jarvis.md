# ADR 0053: A Local AI category, and Iron-Jarvis

Status: accepted (2026-12-01).

## Context

- **Only two engines were offered.** The AI Agents page's "Run models on this computer"
  section has Ollama and llama.cpp (ADR 0023). Newer engines run models that those two
  don't run well on a gaming PC: large mixture-of-experts (MoE) models split between the
  graphics card, memory and disk.
- **The person who owns TulsiOS asked for:**
  - a category of popular inference engines, including Strata, Radiance, FreeToken and
    Basalt, with no MLX (TulsiOS doesn't run on Apple Silicon);
  - Unsloth Studio among the desktop apps;
  - Iron-Jarvis, a colleague's agent with a browser dashboard that is strong at browser
    workflows.
- **Some engines only run on particular graphics cards:**
  - Basalt: NVIDIA Blackwell (RTX 50-series);
  - Radiance: AMD RDNA4 (RX 9000) for its own kernels;
  - FreeToken: NVIDIA with CUDA 13.
- **Iron-Jarvis is source-available, not free software:** Apache 2.0 with the Commons
  Clause. It may not be sold or offered as a paid service. The category pages hold free
  software only (ADR 0051).

## Decision

- **A "Local AI" category**, in the sidebar after Development, in `categories.json`:
  - **Engines:** Ollama, llama.cpp, Strata, Basalt, Radiance, vLLM, mistral.rs, exo,
    RamaLama, llama-swap. LocalAI is left out while tulsipkgs marks it broken.
  - **Desktop apps:** Jan, KoboldCpp, Unsloth Studio (`unsloth-desktop`, AGPL).
  - **Open WebUI** (a chat in the browser) is unfree in tulsipkgs, as its licence forbids
    removing its branding, so it is in the Unfree section (ADR 0054) with LM Studio.
- **Two optional fields per app** in the category schema:
  - `needs`: a line on the card about what it needs, e.g. "An NVIDIA RTX 50-series
    (Blackwell) graphics card".
  - `variants` (`nvidia`, `amd`, `other-gpu` → attr): Install picks the build for this
    computer's graphics, e.g. `ollama-cuda` or `strata-rocm`.
    - `ai_check.gpu_kind()` reads it from `/sys`, without nvidia-smi, so the window
      opens quickly. Any card that isn't integrated counts.
    - A computer without the hardware still sees and can install every engine (the
      owner's choice). The `needs` line says what it takes.
- **The AI Agents page** keeps Ollama and llama.cpp with the hardware check, and gets a
  **More Engines in Local AI…** link.
- **New packages in tulsipkgs**, built from source:
  - **`strata`** (MIT): NVIDIA, for RTX 20 to 50 (sm 75/86/89/120), with CUDA 13.0, the
    version Strata's own Nix notes ask for. It installs its Terminal (the `strata`
    command) with the engine where the Terminal looks for it, `engine/BUILD.json`
    included.
  - **`strata-rocm`**: for AMD RDNA3 and RDNA4, with ROCm 7.2.
  - **`basalt-llm`** (MIT; `basalt` was taken by an unrelated notes app): CUDA 13.0,
    sm 120. It includes its Python server, with `basalt serve` pointed at a Python that
    has the server's requirements.
  - **`radiance-llm`** (Apache 2.0; `radiance` is kept for a removed lighting
    simulator): HIP for RDNA3, RDNA3.5 and RDNA4 against tulsipkgs' ROCm 7.2, with a
    CPU fallback. Upstream supports ROCm 7.2 alongside 10.1.
  - **`iron-jarvis`** (unfree):
    - the Python daemon (127.0.0.1:8787);
    - the Next.js dashboard as its standalone server (localhost:3000);
    - the browser add-on, to load unpacked.
    - Its `iron-jarvis` command starts both servers in the folder it was started in,
      keeps one state home (`~/.local/share/iron-jarvis`), and opens the browser.
    - `passthru.tests.health` checks that the daemon answers `/health`.
  - **`python3Packages.pdf-inspector`**, which Iron-Jarvis needs.
- **FreeToken is deferred.**
  - Its upstream ships only prebuilt wheels.
  - It pins torch below 2.15, and tulsipkgs has 2.15.
  - Building it here first needs PyTorch with CUDA compiled from source (not in the
    binary cache, several hours).
  - It is added once PyTorch-CUDA is built and cached.
- **Iron-Jarvis:**
  - **On the AI Agents page**, in a new section, "Agent apps" (kind `agent-app`).
  - **In the Unfree section** (ADR 0054), and on `tulsi.daemon.unfreeAgents`, so its
    licence is accepted before it installs.
  - **Under Starah** (`data/agent-clis.json`): started in a terminal, `iron-jarvis` runs
    as `starah-iron-jarvis`, in its project folder, at level 1 until the person chooses,
    and Open With Starah offers it.

## Consequences

- **Engines can be found by browsing,** and the right GPU build is installed without
  the person knowing package names.
- **The GPU engines can't be run in CI** (no GPU there): their builds and the
  Software Center's lists are checked, not their speed or correctness.
- **The CUDA builds are large and slow.** They are built once and pushed to the Attic
  cache.
- **Iron-Jarvis's browser add-on runs in the person's own browser.** Through it, the
  agent works in tabs where they are signed in, which is outside Starah's file
  isolation. The wiki says so.

## Testing

- **tulsipkgs:**
  - builds of `strata`, `strata-rocm`, `basalt-llm`, `radiance-llm`, `iron-jarvis` and
    `pdf-inspector`;
  - `iron-jarvis.tests.health`.
- **`tests/test_categories.py`:** `needs`, `variants`, `attr_for`, an unknown graphics
  kind refused, and the Local AI and Unfree categories present.
- **`tests/test_ai.py`:** `gpu_kind` for NVIDIA without nvidia-smi, AMD, an APU, Intel
  and another card; the `agent-app` kind.
- **`checks.ai-agents-index`:** every category app and variant is in the index.
- **`checks.software-center`:** opens Local AI and Unfree, with screenshots.
