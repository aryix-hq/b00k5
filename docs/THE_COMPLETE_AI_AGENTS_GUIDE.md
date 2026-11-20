# The Complete Guide to `ai-agents`: What It Has Become, What It Can Do, and How It Works

> **A Layman's Blueprint of the Autonomous Software Engineering & Agency Operating System**  
> *Synthesizing 45+ Research Spikes (`RES-001`–`RES-045`), 47+ Features (`FEAT-001`–`FEAT-047`), 52+ Implementation Plans (`PLAN-001`–`PLAN-052`), and 88 Verified Zero-Token Local Actions (`ACT-01`–`ACT-88`).*

---

## 1. What Has This Repository Become? (The Big Picture)

If you step back and look at the software industry today, most "AI tools" are simple wrappers: you type a prompt into a chat window, it sends the text to a cloud server (costing you money per token), and gives you back code that might look convincing at first glance but often fails in production because it hallucinated libraries, missed security holes, or used fake placeholder names.

**`ai-agents` is something fundamentally different.**

Over the course of 45+ research spikes and 50+ production implementations, this repository has evolved into a **fully autonomous, sovereign software engineering company in a box**.

It is an operating system for building, auditing, testing, defending, and growing production-grade software:
- It employs **53 specialized AI agent roles** (Architect, Full-Stack Developer, QA Engineer, CISO, Bug Hunter, DevOps SRE, Chartered Accountant, Motion Designer, SEO Master, YC-style Advisor, and more).
- It runs on a **Hybrid Local + Cloud Engine**: Over 90% of routine coding, git commits, code reviews, threat scans, evaluation tests, and animations run **100% locally on your machine at $0 cloud tokens** using local Ollama models (`qwen2.5-coder:14b`, `deepseek-r1:14b`) and lightning-fast Python standard library scripts. Cloud models (Claude 3.5 Sonnet, Gemini Pro) are reserved strictly as high-level review gates.
- It enforces **Deterministic Anti-"Vibe Coding" Invariants**: Code cannot be merged simply because "it looks good." It must pass unbypassable mathematical rules, live container tests, zero-mock regression suites, and 5-pass specification reviews.

```mermaid
flowchart TD
    User(["Human Engineer / Founder"]) --> CLI["ai-agents CLI & Antigravity Orchestrator"]
    
    subgraph CoreOS["ai-agents Sovereign Operating System"]
        CLI --> Lifecycle["The 4-Stage Lifecycle (Research -> Spec -> Plan -> Execution)"]
        CLI --> Swarm["Multi-Agent Swarm (53 Domain Agents)"]
        CLI --> AntiVibe["Anti-Vibe Code Reviewer & Colang Guardrails (<5ms)"]
        CLI --> Hybrid["Model Router ($0 Local Ollama vs Frontier Cloud)"]
    end

    subgraph Engines["10 Production Subsystems ($0 Cloud Tokens)"]
        E1["1. Fullstack TDD & AST Compaction"]
        E2["2. Offensive Security & Bug Hunting"]
        E3["3. Ephemeral Staging & CI/CD DevOps"]
        E4["4. Creative Multimedia & 3D Diffusion"]
        E5["5. Frontier Labs Guardrails & Fuzzing"]
        E6["6. Search Intelligence & Technical SEO"]
        E7["7. Statutory Ledger & Compliance (CA/ISO)"]
        E8["8. Business Statecraft & YC Advisory"]
        E9["9. Ranking, Token Budgeting & Caching"]
        E10["10. Downstream Project Propagation"]
    end

    CoreOS --> Engines
    Engines --> Output(["Bulletproof Production Software & Verified Artifacts"])
```

---

## 2. What All Can It Do? (The 10 Major Subsystems)

To understand the breadth of what this repository can do, imagine ten distinct departments of a high-tech company, all available from a single terminal command:

### 1. Autonomous Software Engineering & Self-Healing TDD
- **Local Code Synthesis (`local-coder.sh`)**: Writes feature code and generates clean git diffs locally through Ollama at $0 cost.
- **Autonomous TDD Self-Healing (`local-tdd-loop.py`)**: Runs your unit tests, detects failures, inspects stack traces, rewrites code to fix bugs, and repeats in a loop until all tests turn green.
- **AST Source-to-Sink Taint Analysis (`local-taint-analyzer.py`)**: Reads the Abstract Syntax Tree (AST) of your Python, JavaScript, and TypeScript files to trace untrusted user input directly into dangerous execution sinks (SQL injection, command injection, path traversal).
- **Context Compactor (`local-context-compactor.py`)**: Strips away implementation noise from large libraries to leave only clean type signatures, shrinking context by up to **90%**.
- **Workspace Guard (`workspace-guard.py`)**: Freezes directories outside the active task scope so an AI agent cannot accidentally edit unrelated production files.

### 2. The 20-Point Anti-Vibe Defense Shield & Pre-PR Code Reviewer
- **Sub-50ms Pre-PR Code Reviewer (`local-code-reviewer.py`)**: Scans git diffs against **34 deterministic invariants** before any code is allowed to be pushed.
- **Universal Dummy Name Ban (`INV-06`)**: Absolute zero tolerance for fake names (`Acme Corp`, `Dummy Co`, `John Doe`, `test@example.com`). All test fixtures and seeds must use authentic domain entities.
- **Decoupled Two-Axis Review (`two-axis-reviewer.py`)**: Separates PR review into two independent axes:
  - *Axis 1 (Standards)*: Does the code meet strict technical standards (no SQLi, no BOLA, proper auth)?
  - *Axis 2 (Spec Alignment)*: Does the code actually implement the business requirements defined in the spec?
- **Google Elephant-Goldfish 5-Pass Spec Review (`egm-goldfish.py`)**: Prevents confirmation bias by stripping conversational memory and using a stateless "Goldfish" agent to evaluate specifications cold across 5 rigorous passes (Zoom-Out, Comprehension, Critic, Intermediate Zoom-Out, and Readiness).
- **Monorepo Component Contracts (`egm-peanuts.py`, `INV-DOC-02`)**: Scaffolds leaf-level `README.md` contracts ("Peanuts") for every code package, cutting monorepo exploration tokens by >85%.
- **Spec-to-Code AST Drift Detection (`egm-drift.py`, `INV-DOC-03`)**: Parses your code's routing decorators and compares them against written documentation to catch undocumented live endpoints or phantom doc endpoints.

### 3. Autonomous DevOps & Ephemeral Staging Lifecycle
- **Mandatory Ephemeral Staging Standard (`INV-ENV-01`)**: A hard rule for all projects: **Zero testing or database seeding on production**.
- **The Staging Lifecycle**: `Start Isolated Container -> Inject Domain Seeds -> Execute Zero-Mock Tests -> Export Staging Attestation Certificate -> Destroy and Delete Container`.
- **Zero Orphaned Containers**: After test verification, test ports and containers are completely destroyed, preventing security leaks.
- **CI/CD Container Registry Standard**: Automated GitHub Actions pipelines that build and publish immutable Docker images to the GitHub Container Registry (`ghcr.io`) with automated Trivy vulnerability scanning.

### 4. Offensive Security, Bug Hunting & Red Teaming
- **78 Modular Offensive Security Skills**: Comprehensive coverage across SQL injection, SSRF, IDOR/BOLA, XXE, CSRF, JWT cracking, OAuth tampering, race conditions, and deserialization gadget chains.
- **Strix Autonomous Dynamic Penetration Tester (`strix-dynamic-pentest`)**: Spins up live containerized targets, executes safe proof-of-concept exploits, and generates verified HackerOne/Bugcrowd vulnerability reports with git patches.
- **Defensive Dark Web Threat Intelligence (`darkweb-monitor.py`)**: Monitors public ransomware Dedicated Leak Sites (DLS) and paste sites over Tor SOCKS5 to check if company domains or credentials appear in breach dumps.
- **OSINT Reconnaissance (`socmint`)**: Footprints developer handles and assets across 150+ public code repositories, package managers, and communities without noisy network scanning.
- **Canary Deception Engine (`canary-tokens.py`)**: Generates and plants realistic decoy AWS keys, database URIs, and webhook tokens in code to tripwire unauthorized intrusion attempts.

### 5. Frontier AI Labs Capability Extraction Suite
Synthesizes the best open-source ideas from **Anthropic, OpenAI, NVIDIA, Google, and xAI**:
- **Anthropic Structured XML Prompt Delimiters (`agent-transpiler.py`)**: Compiles agent definitions into canonical XML boundaries (`<agent_identity>`, `<operating_invariants>`, `<delegation_rules>`, `<tool_usage>`, `<scratchpad>`) across 5 IDE targets (Claude Code, Cursor, Windsurf, Aider, Gemini CLI), eliminating prompt injection and instruction bleed.
- **OpenAI Typed Agent Handoffs & DAG Acyclicity (`agent-handoff.py`, `INV-AGENT-01`)**: Enforces typed delegation contracts between subagents, mathematically preventing infinite circular ping-pong loops ($A \to B \to A$).
- **OpenAI Zero-Dependency Simple-Evals Runner (`simple-evals.py`)**: Standalone benchmark harness evaluating model reasoning, coding invariants, and JSON compliance in $<0.05$ seconds with zero external pip packages.
- **NVIDIA NeMo Colang Guardrails (`agent-guardrails.py`, `.agents/guardrails/rules.co`)**: Lightning-fast ($<5\text{ms}$) multi-tier guardrails:
  - *Input Rails*: Shields against prompt injections and system prompt theft.
  - *Action Rails*: Blocks destructive shell commands (`rm -rf /`, `DROP DATABASE`) and illegal production test suite runs.
  - *Output Rails*: Redacts live API keys and cleans up dummy names.
- **Google OSS-Inspired Invariant Mutation Fuzzer (`invariant-fuzzer.py`)**: Synthesizes 50+ code mutations to test the code reviewer itself, proving mathematically that our pre-push gates achieve a **100% mutation kill rate**.
- **xAI `x-algorithm` Heavy Ranker & Visibility Filters (`candidate-ranker.py`)**: Two-stage retrieval that scores local files using BM25, entity relevance, and freshness decay, applying deduplication (Jaccard $>0.8$) and diversity caps to eliminate context bloat.
- **OpenAI Fast Offline Tokenizer & Context Budgeter (`fast-tokenizer.py`)**: Sub-millisecond BPE-aligned token counter matching `cl100k_base` standards with context saturation alerts (Safe <60%, Warning 60-80%, Critical >80%) across 5 frontier model profiles.
- **Anthropic Ephemeral Prompt Cache Breakpoint Optimizer (`context-cache-optimizer.py`)**: Aligns static prompt prefixes to 1024-token cache blocks (`cache_control: {"type": "ephemeral"}`) and detects cache poisoning (timestamps, UUIDs) to ensure $>90\%$ prompt cache efficiency.
- **Google Antigravity Swarm Coordinator (`swarm-coordinator.py`)**: Manages agent rosters, task slicing across parallel workers, and asynchronous shared board state.
- **NVIDIA Nemotron Synthetic Adversarial Stress Tester (`adversarial-fuzzer.py`)**: Tests guardrails against 30+ synthetic jailbreaks, verifying a 100% defense rate.

### 6. Creative Multimedia Suite ($0 Cloud Tokens)
- **Local Voice Synthesis (TTS) (`bin/ai-agents tts`)**: Zero-token speech synthesis using Kokoro-82M and AI4Bharat IndicTTS across English and 13+ Indian languages.
- **Professional NLE Video Automation (`bin/ai-agents video`)**: Programmatic XML timeline generation for Final Cut Pro (FCPXML), DaVinci Resolve Studio API automation, and iMovie rough-cut assembly.
- **Headless 3D & Diffusion Pipeline (`bin/ai-agents creative`)**: Headless Blender Python scripting (bpy), ControlNet depth extraction, and local ComfyUI Stable Diffusion image generation.
- **Mathematical & Code Animation (`bin/ai-agents animate`)**: Generates 3Blue1Brown-style LaTeX math animations via Manim and 20 distinct code-driven animation styles (Canvas 2D, WebGL, SVG).
- **Audio Foley & Stem Separation**: Generates UI swooshes and room tones via AudioLDM 2, and separates mixed audio into 4 isolated audio tracks (vocals, drums, bass, other) via Demucs.
- **Rotoscoping & 3D Parallax**: Extracts 16-bit depth maps via Depth-Anything V2 and performs green-screen-free video object segmentation via Meta SAM 2.
- **Editorial Graphics**: Synthesizes Typst PDF publications, Excalidraw vector whiteboards, and programmatic React/Remotion video compositions.

### 7. Search Intelligence, Technical SEO & Agentic Web Standards
- **OpenSEO Search Engine (`open-seo`)**: Keyword research, intent clustering, SERP competitive analysis, backlink discovery, and AI search visibility (GEO).
- **Agentic Web Standards (`llms.txt`)**: Automatically compiles and validates curated `/llms.txt` and `/llms-full.txt` files per the llmstxt.org standard so AI agents can ingest your documentation cleanly.
- **Strict Schema.org Rich Results Validator (`schema-validator.py`, `INV-SEO-01`)**: Validates JSON-LD metadata for SoftwareApplication, Organization, Article, Product, and FAQPage against Google Rich Results rules.
- **Deterministic Heading Hierarchy Linter (`technical-seo-linter.py`, `INV-SEO-02`)**: Enforces sequential heading structures (`<h1>` $\to$ `<h2>` $\to$ `<h3>`; zero level skips), canonical links, OpenGraph metadata, and descriptions.

### 8. Statutory Ledger Compliance, ISO 27001 & Corporate Governance
- **Chartered Accountant (CA) Statutory Compliance (`ca-statutory-compliance`)**: Audits double-entry ledger invariants, Indian Schedule III rounding, Dual GST Place of Supply rules, and TDS withholding rates.
- **ISO/IEC 27001:2022 Lead Auditor (`iso27001-auditor`)**: Evaluates Information Security Management Systems (ISMS) across Core Clauses (4–10), Statement of Applicability (SoA), and all 93 Annex A controls.
- **Corporate Legal & Privacy Audit (`legal-hr-people`)**: Reviews Terms of Service, GDPR/DPDP data protection, and contractor onboarding agreements.

### 9. Business Statecraft, Sales Strategy & YC Partner Advisory
- **Classical Statecraft & Defensive Power Dynamics (`statecraft-saptanga`)**: Synthesizes Kautilya's Arthashastra (Saptanga & Upayas), Sun Tzu's Art of War, and Musashi's Five Rings into defensive technical architecture and conflict resolution.
- **YC Partner Office Hours (`office-hours`)**: Runs 6 forcing questions challenging premises, finding the sharpest product wedge, and eliminating scope bloat before writing code.
- **Enterprise Deal Strategy (`sales-meddpicc`)**: B2B sales deal qualification using the MEDDPICC framework and Mutual Action Plans (MAPs).
- **Diagnostic-Led Growth (`diagnostic-led-growth`)**: Outbound prospecting playbooks, lead data hygiene, and personalized pitches.

### 10. Downstream Project Propagation & Multi-Repo Management
- **One-Command Standardization (`ai-agents propagate <TARGET_DIR>`)**: Instantly copies all global rules, pre-commit hooks, pre-push reviewers, Colang guardrails, and deployment runbooks to any other repository (such as `/Users/adithya/Code/b00k5`).
- **Standardized Context Templates**: Guarantees that every repository downstream conforms to the exact same 6-Core Living Context standard (`prd.md`, `architecture.md`, `rules.md`, `design.md`, `tasks.md`, `memory.md`).

---

## 3. How Does It Do It? (The Architecture Under the Hood)

To understand *how* the system accomplishes this without spiraling into massive cloud costs or chaotic outputs, look at its four foundational architectural pillars:

### Pillar 1: The Zero-Token Local Core ($0 Cloud Spend)
Most agent systems burn paid API tokens for everything—including formatting JSON, counting characters, checking syntax, and reviewing code.

`ai-agents` flips this model upside down:
1. **Mechanical & Static Tasks**: 100% executed by **pure Python standard library scripts** in `bin/`. These scripts check regex invariants, parse AST syntax trees, count BPE tokens, and validate schemas in **less than 50 milliseconds**.
2. **Routine Code & Text Generation**: Routed to **local Ollama models** (`qwen2.5-coder:14b` for coding, `deepseek-r1:14b` for reasoning) running on your local machine.
3. **Cloud Frontier Models (Claude, Gemini, GPT-4o)**: Used exclusively for Stage 1 discovery synthesis, high-level Architecture Decision Records (ADRs), and final CISO security sign-offs.

### Pillar 2: The 4-Stage Lifecycle (Zero Random Coding)
In `ai-agents`, an agent is forbidden from jumping directly into writing code. All initiatives follow a strict progression:
- **Stage 1 (Research)**: Deep research spikes, competitor benchmarking, and threat modeling documented in `wiki/research/RES-XXX.md`.
- **Stage 2 (Product)**: Product Manager drafts `wiki/features/FEAT-XXX.md` with explicit RICE scores (Reach, Impact, Confidence, Effort) and user personas.
- **Stage 3 (Planning)**: Planning Trio (@architect, @devops-sre, @qa) drafts phased implementation milestones in `wiki/plans/PLAN-XXX.md` with concrete verification gates.
- **Stage 4 (Execution)**: Feature branch created (`feat/*`), phased coding, zero-mock testing, defect logging, and Engineering Manager sign-off before merging to `main`.

### Pillar 3: Physical Rails Instead of "Polite Prompts"
Traditional agents rely on prompt instructions: *"Please do not delete system files."* An attacker or confused model easily ignores this.

`ai-agents` uses **hard physical rails**:
- **NVIDIA Colang Action Rails**: When an agent attempts to execute a shell command, the command is intercepted by `bin/agent-guardrails.py`. If it matches a destructive pattern (`rm -rf /`, `DROP DATABASE`, or `--no-verify`), the execution is killed before the operating system ever receives it.
- **Pre-Push Git Hooks**: When code is committed or pushed, `.git/hooks/pre-push` deterministically runs `bin/local-code-reviewer.py` and `bin/cloudflare-audit.py`. If a single blocker is found (e.g. an unscoped SQL query or a placeholder name like `Acme Corp`), the git push is physically aborted.

### Pillar 4: The 6 Living Context Documents
To prevent context drift and hallucination across multi-week projects, every project maintains 6 canonical, synchronized Markdown documents:
1. `prd.md`: What problem are we solving, and what are the user workflows?
2. `architecture.md`: How is the system architected, what are the database schemas, and what are the versioned API contracts?
3. `rules.md`: What are the coding rules, anti-vibe invariants, and PR checklists?
4. `design.md`: What are the UI tokens, dark mode palettes, and component states?
5. `tasks.md`: What is currently in backlog, in progress, and done?
6. `memory.md`: What architectural lessons, versions, and anti-patterns have we learned?

---

## 4. How to Use It (Common Everyday Workflows)

Here is a quick cheat-sheet for how you or your agents interact with this repository in daily work:

| Goal / Workflow | Terminal Command | What Happens Behind the Scenes |
| :--- | :--- | :--- |
| **Check System Status** | `./bin/ai-agents status` | Reports Ollama connectivity, active project memory, and total tokens saved. |
| **Rank & Filter Research** | `./bin/ai-agents rank -q "ledger rules" -t wiki/` | Uses xAI Heavy Ranker to score and deduplicate candidate documents in $<1$ms. |
| **Count Tokens & Saturation** | `./bin/ai-agents count-tokens <file> -m qwen2.5-coder:14b` | Calculates exact BPE tokens and warns if context saturation exceeds 60% or 80%. |
| **Optimize Prompt Caching** | `./bin/ai-agents cache-optimize -s prompt.txt --optimize` | Aligns static prompt prefixes to 1024-token blocks and removes cache poisoning. |
| **Coordinate Agent Swarm** | `./bin/ai-agents swarm-sync slice -n qa -t "api,ui,db" -b "test"` | Slices tasks across 3 parallel workers and checks that delegation DAG is cycle-free. |
| **Audit Code Invariants** | `./bin/ai-agents antivibe` | Audits git diff against all 34 anti-vibe gates in $<0.05$s ($0 tokens). |
| **Two-Axis PR Review** | `python3 bin/two-axis-reviewer.py --base main --spec <FEAT>` | Decouples review into Standards Axis vs Specification Alignment Axis. |
| **Run Dynamic Pentest** | `./bin/ai-agents pentest http://127.0.0.1:8080` | Executes automated penetration test and outputs 7-Question HackerOne report. |
| **Generate LLMS.txt** | `./bin/ai-agents llms-txt generate` | Scans repository docs and synthesizes standardized `/llms.txt` and `/llms-full.txt`. |
| **Validate Schema.org** | `./bin/ai-agents schema-validate index.html` | Checks JSON-LD scripts against Google Rich Results required properties. |
| **Lint Heading Structure** | `./bin/ai-agents seo-lint index.html` | Enforces sequential `<h1>` $\to$ `<h2>` $\to$ `<h3>` progressions and OpenGraph tags. |
| **Test Guardrail Defense** | `./bin/ai-agents fuzz-jailbreak` | Fires 30+ synthetic adversarial jailbreaks at guardrails to verify 100% defense. |
| **Propagate to Another Project** | `./bin/ai-agents propagate /Users/adithya/Code/b00k5` | Copies all rules, scripts, guardrails, and templates to another codebase. |

---

## 5. Summary: What This Means for You

In plain terms:
- **You have eliminated "vibe coding."** Software is designed systematically, verified by automated mathematical linters, and tested in ephemeral staging containers before touching production.
- **You have eliminated cloud token waste.** 90% of the heavy lifting runs locally on your machine at zero dollar cost and millisecond speeds.
- **You have a complete engineering department at your fingertips.** Whether you need an offensive security audit, a double-entry ledger check, a 3Blue1Brown mathematical animation, or an automated PR review, the tools and agents are pre-configured, tested, and ready to execute.
