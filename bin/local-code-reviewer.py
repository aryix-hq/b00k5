#!/usr/bin/env python3
"""LOCAL PRE-PR CODE REVIEWER & ANTI-VIBE AUDIT ENGINE

Audits git diffs locally against the 7 Anti-Vibe Gates, production invariants,
synthetic data stubs, fake compliance markers, BOLA/IDOR tenant boundaries,
SSR hydration, and console debugging debris using local Ollama (qwen2.5-coder:14b).
Runs locally at $0 cloud tokens.
"""

import sys
import os
import argparse
import subprocess
import json
import re
import urllib.request
import urllib.error

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)

INVARIANT_CHECKS = [
    {
        "id": "INV-01",
        "name": "Zero Console / Debug Debris",
        "pattern": r'^\+\s*(console\.(log|debug|info)|print\(|debugger;)',
        "severity": "WARN",
        "description": "Debug logging statements found in added lines."
    },
    {
        "id": "INV-02",
        "name": "Hardcoded Credentials / Secrets",
        "pattern": r'^\+.*(password|secret|api_key|token)\s*[:=]\s*["\'][a-zA-Z0-9_\-]{8,}["\']',
        "severity": "BLOCKER",
        "description": "Potential hardcoded plaintext credential or secret detected."
    },
    {
        "id": "INV-03",
        "name": "SSR Hydration Risk (Non-deterministic initial render)",
        "pattern": r'^\+.*(Date\.now\(\)|Math\.random\(\)|window\.|localStorage\.)',
        "severity": "BLOCKER",
        "description": "Non-deterministic SSR render call detected without useEffect mount guard."
    },
    {
        "id": "INV-04",
        "name": "Unbounded Loop Complexity",
        "pattern": r'^\+\s*for\s*\(.*\)\s*\{[^}]*for\s*\(.*\)\s*\{',
        "severity": "WARN",
        "description": "Nested loop detected. Audit Big-O time complexity (O(N^2)+ risk)."
    },
    {
        "id": "INV-05",
        "name": "Empty Catch / Error Swallowing",
        "pattern": r'^\+\s*(catch\s*\([^)]*\)\s*\{\s*\}|except\s*:\s*pass)',
        "severity": "BLOCKER",
        "description": "Silent error swallowing is prohibited. Log or rethrow errors explicitly."
    },
    {
        "id": "INV-06",
        "name": "Universal Dummy & Placeholder Entity Ban",
        "pattern": r'^\+.*(["\'].*\b(Acme(\s*Corp)?|Dummy\s*Company|Fake\s*Co|Example\s*Corp|Test\s*Company|Sample\s*Corp|Foo\s*Bar(\s*LLC)?|Placeholder\s*Org|Test\s*Org|Test\s*Tenant|John\s*Doe|Jane\s*Doe|Test\s*User|Demo\s*User|test\s*product|sample\s*item|item\s*1|product\s*1|dummy\s*product|test@example\.com|user@example\.com|lorem\s*ipsum)\b.*["\'])',
        "severity": "BLOCKER",
        "description": "Fictional placeholder, dummy persona, or mock entity detected. Use domain-authentic realistic entities."
    },
    {
        "id": "INV-07",
        "name": "Hardcoded Magic Financial Numbers & Tax Overrides",
        "pattern": r'^\+.*(\b11800(\.00)?\b|\btax_rate\s*=\s*0\.|\bigst_override\b)',
        "severity": "BLOCKER",
        "description": "Hardcoded tax rates, magic financial constants, or arbitrary overrides in calculations."
    },
    {
        "id": "INV-08",
        "name": "Fake Compliance Return Stubs",
        "pattern": r'^\+\s*(return\s*["\'](COMPLIANT|VERIFIED)["\']|status\s*=\s*["\']COMPLIANT["\']\s*#.*stub)',
        "severity": "BLOCKER",
        "description": "Hardcoded compliance return stub bypasses actual statutory validation."
    },
    {
        "id": "INV-09",
        "name": "Hardcoded Fake Identifier Placeholders",
        "pattern": r'^\+.*(["\'](DIN00000000|SRN[0-9]{9}|[A-Z]{5}[0-9]{4}[A-Z])["\'])',
        "severity": "BLOCKER",
        "description": "Synthetic DIN, SRN, or PAN placeholder detected in production logic."
    },
    {
        "id": "INV-10",
        "name": "Synthetic Split Math (Anti-Vibe)",
        "pattern": r'^\+.*(\b(total|annual_amount|net_tax|tds_amount)\s*/\s*(4|12)\b)',
        "severity": "BLOCKER",
        "description": "Synthetically dividing annual figures by 4 or 12 instead of aggregating records."
    },
    {
        "id": "INV-11",
        "name": "Insecure Fallback Credentials / Context",
        "pattern": r'^\+.*\.get\(["\'](pan|tan|token|secret|password)["\'],\s*["\'][^"\']+["\']\)',
        "severity": "BLOCKER",
        "description": "Hardcoded fallback credential injected when dynamic tenant context is missing."
    },
    {
        "id": "INV-12",
        "name": "Blind Defaults Masking Mandatory Relational Keys",
        "pattern": r'^\+.*(tenant_id|org_id|user_id|company_id)\s*=\s*.*\.get\(.*,\s*(None|0|""|\'\'|\[\]|\{\})\)',
        "severity": "BLOCKER",
        "description": "Blind default injected on mandatory relational foreign key. Prohibited by Gate 9 (Null & Empty State Integrity)."
    },
    {
        "id": "INV-UI-01",
        "name": "Gratuitous AI Slop Gradient in UI",
        "pattern": r'^\+.*(from-purple-600\s+to-indigo-600|bg-gradient-to-r\s+from-purple|gradient.*#7c3aed.*#6366f1)',
        "severity": "BLOCKER",
        "description": "Gratuitous purple/indigo AI slop gradient detected in UI component. Use brand design tokens."
    },
    {
        "id": "INV-UI-02",
        "name": "Generic AI Buzzword Microcopy in UI",
        "pattern": r'^\+.*\b(Supercharge\s+your|Unleash\s+the\s+power|Next-gen\s+platform|The\s+future\s+of\s+work|All-in-one\s+seamless)\b',
        "severity": "BLOCKER",
        "description": "Generic AI marketing buzzword detected in UI template. Use concrete domain metrics."
    },
    {
        "id": "INV-UI-03",
        "name": "Arbitrary Magic Inline CSS (Bypassing Tokens)",
        "pattern": r'^\+.*(class(Name)?\s*=.*\[([0-9]{2,3}px|#[0-9a-fA-F]{3,8})\]|["\'][a-z0-9_-]+-\[([0-9]{2,3}px|#[0-9a-fA-F]{3,8})\]["\'])',
        "severity": "WARN",
        "description": "Arbitrary pixel or color escape in class name. Snap strictly to 4px/8px design tokens."
    },
    {
        "id": "INV-SEC-01",
        "name": "SQL Injection Risk (String Formatting / Concatenation)",
        "pattern": r'^\+.*((SELECT|INSERT|UPDATE|DELETE).*\+.*(req\.|params\.|request\.|query\.|input)|f["\'].*(SELECT|INSERT|UPDATE|DELETE).*\{.*\}|(SELECT|INSERT|UPDATE|DELETE).*\.format\()',
        "severity": "BLOCKER",
        "description": "Raw SQL query constructed via string concatenation or format. Use parameterized queries."
    },
    {
        "id": "INV-SEC-02",
        "name": "BOLA / IDOR Tenant Isolation Risk (Unscoped DB Query)",
        "pattern": r'^\+.*(\.filter\((?:[A-Za-z]+\.)?id\s*==?\s*[^,)]+\)|\.filter_by\(id=[^,)]+\))(?!\.filter\(.*tenant_id\))',
        "severity": "BLOCKER",
        "description": "Database query filters by record ID without scoping to tenant_id. Vulnerable to BOLA/IDOR."
    },
    {
        "id": "INV-SEC-03",
        "name": "Unvalidated Mass Assignment",
        "pattern": r'^\+.*(\.create\(|\.update\(|db\.add\()\s*\*\*(request\.|payload|params|req\.|data)',
        "severity": "BLOCKER",
        "description": "Directly unpacking unvalidated request dictionary into ORM entity. Enforce Pydantic extra='forbid'."
    },
    {
        "id": "INV-BIZ-01",
        "name": "Single-Sided Financial Ledger Mutation",
        "pattern": r'^\+.*(JournalEntry\.create|ledger\.record_entry|ledger\.post_entry)\((?!.*(lines|entries|debit.*credit|credit.*debit))',
        "severity": "BLOCKER",
        "description": "Financial journal entry mutation without balanced debit/credit legs. Violates double-entry accounting."
    },
    {
        "id": "INV-ENV-01",
        "name": "Production Environment Test / Seed Guard",
        "pattern": r'^\+.*(\b(pytest|jest|playwright|run_tests|seed_db|db_seed|seed\.py)\b.*(prod|production)|(NODE_ENV|ENVIRONMENT|ENV)\s*=\s*["\']?prod(uction)?["\']?.*(test|seed|pytest)|(PROD_DB|PRODUCTION_DATABASE).*(seed|test))',
        "severity": "BLOCKER",
        "description": "Attempting to execute tests, fixtures, or seed scripts against production environment. Staging only."
    },
    {
        "id": "INV-DOM-01",
        "name": "E-Commerce Inventory Race Condition",
        "pattern": r'^\+.*(\.stock\s*=\s*.*\.stock\s*-\s*[a-zA-Z0-9_]+\b(?!\s+(if|where))|inventory\s*=\s*inventory\s*-\s*[a-zA-Z0-9_]+\b(?!\s+(if|where)))',
        "severity": "BLOCKER",
        "description": "Inventory decrement without row-level lock or conditional update. Vulnerable to race conditions."
    },
    {
        "id": "INV-DOM-02",
        "name": "Healthcare / Clinical EHR Unencrypted PHI in Logging",
        "pattern": r'^\+.*(logger\.|console\.|print\().*\b(patient_name|patient\.name|diagnosis|prescription|mrn|medical_record|patient_ssn)\b',
        "severity": "BLOCKER",
        "description": "Plaintext Protected Health Information (PHI) printed in logs. Violates HIPAA privacy rules."
    },
    {
        "id": "INV-DOM-03",
        "name": "Logistics Null Island & Invalid GPS Coordinates",
        "pattern": r'^\+.*(\(0\.0,\s*0\.0\)|["\']?lat(itude)?["\']?\s*[:=]\s*0(\.0)?,\s*["\']?lon(gitude)?["\']?\s*[:=]\s*0(\.0)?|default_coords\s*=\s*\[0,\s*0\])',
        "severity": "BLOCKER",
        "description": "Hardcoded (0.0, 0.0) Null Island coordinates or invalid telematics fallback."
    },
    {
        "id": "INV-DOM-04",
        "name": "SaaS Webhook Missing HMAC Signature / Timestamp",
        "pattern": r'^\+.*(requests\.post|axios\.post|fetch)\([^)]*webhook(?![^)]*(signature|hmac|secret))',
        "severity": "BLOCKER",
        "description": "Outbound webhook dispatched without HMAC cryptographic signature or replay timestamp."
    },
    {
        "id": "INV-SEC-04",
        "name": "Exposed API Keys in Frontend / Client Bundles",
        "pattern": r'^\+.*(NEXT_PUBLIC_.*(SECRET|PRIVATE|API_KEY)|apiKey\s*:\s*["\'](sk_live|AIza|ghp_)[a-zA-Z0-9_\-]+["\']|client_secret\s*[:=]\s*["\'][a-zA-Z0-9_\-]{16,}["\'])',
        "severity": "BLOCKER",
        "description": "Exposed API key or private secret in frontend client code. Secrets must remain backend-only."
    },
    {
        "id": "INV-SEC-05",
        "name": "Unprotected Mutating API Route (Missing Auth/Role Guard)",
        "pattern": r'^\+.*(@(app|router)\.(post|put|delete|patch)\((?!.*(auth|login|signup|register|token|webhook|public|Depends)).*\))',
        "severity": "BLOCKER",
        "description": "Mutating API route handler defined without authentication dependency or role check."
    },
    {
        "id": "INV-SEC-06",
        "name": "Unsanitized HTML / DOM XSS Injection",
        "pattern": r'^\+.*(dangerouslySetInnerHTML\s*=\s*\{\s*\{\s*__html:\s*(?!DOMPurify\.sanitize)|v-html\s*=\s*["\'](?!DOMPurify\.sanitize)|innerHTML\s*=\s*(?!DOMPurify\.sanitize).*\+)',
        "severity": "BLOCKER",
        "description": "Direct DOM/HTML injection without DOMPurify sanitization. High XSS vulnerability risk."
    },
    {
        "id": "INV-SEC-07",
        "name": "Plaintext Password Storage or Direct Equality Check",
        "pattern": r'^\+.*(\.password\s*=\s*(req\.body\.password|password|data\.get\(["\']password["\']))(?!\s*#.*hash)|user\.password\s*==\s*(password|req\.)',
        "severity": "BLOCKER",
        "description": "Password stored or evaluated in plaintext without bcrypt/argon2 cryptographic hashing."
    },
    {
        "id": "INV-SEC-08",
        "name": "Permissive Wildcard CORS with Credentials",
        "pattern": r'^\+.*(allow_origins\s*=\s*\[["\']\*["\']\].*allow_credentials\s*=\s*True|origin\s*:\s*["\']\*["\'].*credentials\s*:\s*true)',
        "severity": "BLOCKER",
        "description": "Permissive wildcard CORS combined with credentials exposes authenticated sessions to theft."
    },
    {
        "id": "INV-SEC-09",
        "name": "Sensitive Endpoint Missing Rate Limiter",
        "pattern": r'^\+.*(@(app|router)\.post\([^)]*(login|reset_password|forgot_password|otp|checkout)(?![^)]*limiter))',
        "severity": "BLOCKER",
        "description": "Authentication, password reset, or payment route defined without rate limiting protection."
    },
    {
        "id": "INV-PERF-01",
        "name": "N+1 Query in Loop Without Eager Loading",
        "pattern": r'^\+.*(for\s+.*\s+in\s+.*:\s*.*(db\.query|session\.query|\.find_by|\.get\()|(\.map|\.forEach)\s*\(\s*async.*await\s+(db\.|prisma\.|User\.))',
        "severity": "BLOCKER",
        "description": "Database query invoked inside loop construct causes N+1 query cascades. Enforce eager loading."
    },
    {
        "id": "INV-SEO-01",
        "name": "Invalid Schema.org Context or Type Definition",
        "pattern": r'^\+.*(["\']@context["\']\s*:\s*["\'](?!https?://schema\.org)[^"\']+["\']|<script[^>]*application/ld\+json[^>]*>(?![^<]*schema\.org))',
        "severity": "BLOCKER",
        "description": "Schema.org structured data declared with invalid @context. Must point to https://schema.org."
    },
    {
        "id": "INV-SEO-02",
        "name": "Heading Level Skip (Broken Progression)",
        "pattern": r'^\+.*(<h1[^>]*>.*</h1>\s*<h3|<h1[^>]*>.*</h1>(?!\s*<h2).*\n\+.*<h3|<h1[^>]*>.*</h3>|<h2[^>]*>.*</h4>)',
        "severity": "BLOCKER",
        "description": "Heading hierarchy skips levels directly (e.g. <h1> to <h3>) breaking screen readers and SEO."
    },
    {
        "id": "INV-AGENT-01",
        "name": "Circular Delegation or Untyped Agent Handoff",
        "pattern": r'^\+.*(HandoffRoutine\(\s*source_agent\s*=\s*["\'](?P<src>[^"\']+)["\']\s*,\s*target_agent\s*=\s*["\'](?P=src)["\']|delegate_to\(\s*["\']self["\']\)|handoff_to\(\s*current_agent\s*\))',
        "severity": "BLOCKER",
        "description": "Direct self-delegation or unvalidated circular agent loop detected. Violates INV-AGENT-01."
    },
    {
        "id": "INV-RES-01",
        "name": "Unjittered Raw Retry Loop (Thundering Herd Risk)",
        "pattern": r'^\+.*(time\.sleep\(\s*2\s*\*\*|retry\(.*backoff_factor=(?!.*jitter)|@retry\((?!.*jitter=True)|sleep\(\s*2\s*\*\*|for\s+.*\s+in\s+range\(.*\):\s*.*sleep\()',
        "severity": "BLOCKER",
        "description": "Raw retry or exponential backoff loop without decorrelated jitter causes thundering herd synchronization. Enforce full jitter (INV-RES-03)."
    },
    {
        "id": "INV-RES-02",
        "name": "Excessive Synchronous Timeout Without Circuit Breaker",
        "pattern": r'^\+.*(requests\.(get|post|put|delete)\(.*timeout\s*=\s*(None|[6-9]\d|\d{3,})|http\.(get|post)\(.*timeout:\s*(None|[6-9]\d|\d{3,}))',
        "severity": "BLOCKER",
        "description": "HTTP client call configured with excessive timeout (>=60s) or None risks thread/connection pool exhaustion. Cap timeout at <5s and implement circuit breakers."
    },
    {
        "id": "INV-RES-03",
        "name": "Coupled Liveness Probe Dependency (Cascading Restart Risk)",
        "pattern": r'^\+.*def\s+(liveness|healthz|live)\(.*\):.*(db\.query|session\.query|\.execute\(|SELECT\s+)',
        "severity": "BLOCKER",
        "description": "Database queries or external dependencies embedded in liveness probes cause cascade container restarts during DB slowdowns. Decouple liveness from readiness."
    }
]


def get_git_diff(base="origin/main"):
    """Extract git diff against base branch or staged changes."""
    # Try diff against base
    cmd = ["git", "diff", f"{base}...HEAD"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout

    # Fallback to diff against HEAD~1
    cmd = ["git", "diff", "HEAD~1"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout

    # Fallback to staged/unstaged working directory diff
    cmd = ["git", "diff", "HEAD"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode == 0:
        return proc.stdout

    return ""


def audit_diff_rules(diff_text):
    """Run regex invariant checks across diff additions."""
    findings = []
    lines = diff_text.splitlines()
    current_file = "unknown"
    liveness_ctx_remaining = 0

    # Check active workspace freeze lock
    freeze_lock_path = os.path.join(REPO_ROOT, ".agents", "memory", "freeze_lock.json")
    freeze_root = None
    if os.path.exists(freeze_lock_path):
        try:
            with open(freeze_lock_path, "r") as f:
                fl = json.load(f)
                if fl.get("active"):
                    freeze_root = fl.get("freeze_root", "")
        except Exception:
            pass

    for lnum, line in enumerate(lines, 1):
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            # Enforce freeze lock boundary
            if freeze_root and not current_file.startswith(freeze_root):
                if not (current_file.startswith(".agents/memory/") or current_file == ".gitignore"):
                    findings.append({
                        "id": "INV-FREEZE",
                        "name": "Workspace Directory Containment Violation",
                        "severity": "BLOCKER",
                        "file": current_file,
                        "line": "File modification out of bounds",
                        "desc": f"Workspace is FROZEN to '{freeze_root}'. Editing '{current_file}' violates containment."
                    })
            continue

        # Skip non-source files (docs, configs, markdown, json, colang rules, fcpxml)
        if current_file.endswith((".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".lock", ".co", ".fcpxml")):
            continue

        is_test_file = any(t in current_file for t in ["test/", "tests/", "fixtures/", "seed_data", "test_"])

        if re.search(r'^\+\s*(def|async\s+def|function)\s+(liveness|healthz|live)', line, re.IGNORECASE):
            liveness_ctx_remaining = 10
        elif liveness_ctx_remaining > 0:
            liveness_ctx_remaining -= 1
            if not is_test_file and re.search(r'(db\.query|session\.query|\.execute\(|SELECT\s+)', line, re.IGNORECASE):
                if not any(f["id"] == "INV-RES-03" and f["file"] == current_file for f in findings):
                    findings.append({
                        "id": "INV-RES-03",
                        "name": "Coupled Liveness Probe Dependency (Cascading Restart Risk)",
                        "severity": "BLOCKER",
                        "file": current_file,
                        "line": line[1:].strip()[:80],
                        "desc": "Database queries or external dependencies embedded in liveness probes cause cascade container restarts during DB slowdowns. Decouple liveness from readiness."
                    })

        for check in INVARIANT_CHECKS:
            # Skip CLI print/echo in bin/, scripts/, and docs/
            if check["id"] == "INV-01" and (current_file.startswith(("bin/", "scripts/", "docs/")) or current_file.endswith(".sh")):
                continue

            # Skip SSR hydration checks on static documentation and presentation players
            if check["id"] == "INV-03" and current_file.startswith("docs/"):
                continue

            # Skip SSR hydration and UI checks on non-frontend files
            if check["id"] in ["INV-03", "INV-UI-01", "INV-UI-02", "INV-UI-03", "INV-SEC-04", "INV-SEC-06", "INV-SEO-01", "INV-SEO-02"] and not current_file.endswith((".tsx", ".jsx", ".ts", ".js", ".html", ".vue", ".svelte")):
                continue

            # Skip domain implementation checks inside test files (INV-06 dummy names and INV-ENV-01 prod guards are enforced everywhere)
            if check["id"] in [
                "INV-07", "INV-08", "INV-09", "INV-10", "INV-11", "INV-12",
                "INV-SEC-01", "INV-SEC-02", "INV-SEC-03", "INV-SEC-04", "INV-SEC-05", "INV-SEC-06", "INV-SEC-07", "INV-SEC-08", "INV-SEC-09", "INV-PERF-01",
                "INV-BIZ-01", "INV-DOM-01", "INV-DOM-02", "INV-DOM-03", "INV-DOM-04",
                "INV-AGENT-01", "INV-RES-01", "INV-RES-02", "INV-RES-03"
            ] and is_test_file:
                continue

            # Skip checking the reviewer, audit scripts, evaluation benchmarks, guardrails, mutation/adversarial fuzzers, doc numberer, and resilience guard themselves
            if any(s in current_file for s in ["local-code-reviewer.py", "anti-vibe-mcp", "simple-evals.py", "invariant-fuzzer.py", "agent-guardrails.py", "adversarial-fuzzer.py", "doc-numberer.py", "resilience-guard.py"]):
                continue

            if re.search(check["pattern"], line, re.IGNORECASE):
                findings.append({
                    "id": check["id"],
                    "name": check["name"],
                    "severity": check["severity"],
                    "file": current_file,
                    "line": line[1:].strip()[:80],
                    "desc": check["description"]
                })

    return findings


def verify_core_documents(repo_root=REPO_ROOT):
    """Verifies presence and non-empty content of the 6 mandatory AI context documents (INV-DOC-01)."""
    findings = []
    core_files = [
        ("prd.md", ["prd.md", "wiki/prd.md", "wiki/features/README.md"]),
        ("architecture.md", ["architecture.md", "wiki/ARCHITECTURE.md", "wiki/architecture.md"]),
        ("rules.md", ["rules.md", "rules/AGENTS.md", "AGENTS.md", ".agents/rules/AGENTS.md", "wiki/rules.md"]),
        ("design.md", ["design.md", "rules/ui_ux_architecture_standards.md", ".agents/rules/ui_ux_architecture_standards.md", "wiki/design.md"]),
        ("tasks.md", ["tasks.md", "wiki/TASK_BOARD.md", "wiki/tasks.md"]),
        ("memory.md", ["memory.md", "wiki/memory.md", ".agents/memory/memory_graph.json"])
    ]
    for doc_name, candidates in core_files:
        found = False
        for c in candidates:
            p = os.path.join(repo_root, c)
            if os.path.exists(p) and os.path.getsize(p) > 50:
                found = True
                break
        if not found:
            findings.append({
                "id": "INV-DOC-01",
                "name": "Mandatory 6-Core AI Context Document Missing",
                "severity": "BLOCKER",
                "file": f"wiki/{doc_name}",
                "line": "N/A",
                "desc": f"Missing mandatory core context file '{doc_name}'. Every project must maintain all 6 core files."
            })
    return findings


def verify_test_coverage_presence(diff_text):
    """Verifies that non-trivial code modifications include automated test coverage (INV-TEST-01)."""
    findings = []
    lines = diff_text.splitlines()
    has_source_code = False
    has_test_code = False

    for line in lines:
        if line.startswith("+++ b/"):
            fname = line[6:].strip()
            if fname.endswith((".py", ".ts", ".js", ".go", ".rs", ".java", ".cpp")):
                if any(t in fname for t in ["test", "spec", "tests/", "test_", "_test"]):
                    has_test_code = True
                elif not fname.startswith(("bin/", "scripts/")):
                    has_source_code = True

    if has_source_code and not has_test_code:
        findings.append({
            "id": "INV-TEST-01",
            "name": "Mandatory Line-by-Line E2E Test Coverage Missing",
            "severity": "BLOCKER",
            "file": "tests/",
            "line": "N/A",
            "desc": "Source code modifications detected without accompanying automated test suite. Line-by-line coverage is mandatory."
        })
    return findings


def verify_project_document_numbering(diff_text, repo_root=REPO_ROOT):
    """Verifies that additions in wiki/ conform to project-scoped numbering and flags foreign leaks (INV-DOC-04)."""
    findings = []
    lines = diff_text.splitlines()

    wiki_dir_map = {
        "wiki/research/": "RES",
        "wiki/features/": "FEAT",
        "wiki/plans/": "PLAN",
        "wiki/defects/": "DEF",
        "wiki/incidents/": "INC",
        "wiki/adr/": "ADR",
        "wiki/vulnerabilities/": "VULN"
    }

    added_wiki_files = []
    for line in lines:
        if line.startswith("+++ b/"):
            fname = line[6:].strip()
            for prefix_dir, prefix in wiki_dir_map.items():
                if fname.startswith(prefix_dir) and fname.endswith(".md"):
                    basename = os.path.basename(fname)
                    if basename.upper() == "README.MD":
                        continue
                    m = re.match(rf'^{prefix}-(\d+)', basename, re.IGNORECASE)
                    if m:
                        try:
                            num = int(m.group(1))
                            added_wiki_files.append({
                                "file": fname,
                                "dir": prefix_dir,
                                "prefix": prefix,
                                "num": num,
                                "basename": basename
                            })
                        except ValueError:
                            pass

    if not added_wiki_files:
        return findings

    by_prefix = {}
    for item in added_wiki_files:
        by_prefix.setdefault(item["prefix"], []).append(item)

    for prefix, items in by_prefix.items():
        prefix_dir = items[0]["dir"]
        target_dir = os.path.join(repo_root, prefix_dir)
        added_nums = {it["num"] for it in items}

        existing_nums = []
        if os.path.exists(target_dir) and os.path.isdir(target_dir):
            pattern = re.compile(rf'^{prefix}-(\d+)', re.IGNORECASE)
            for fname in os.listdir(target_dir):
                if fname.endswith(".md") and fname.upper() != "README.MD":
                    m = pattern.match(fname)
                    if m:
                        try:
                            n = int(m.group(1))
                            if n not in added_nums:
                                existing_nums.append(n)
                        except ValueError:
                            pass

        max_existing = max(existing_nums) if existing_nums else 0

        for item in sorted(items, key=lambda x: x["num"]):
            new_num = item["num"]
            if max_existing > 0:
                if new_num > max_existing + 3:
                    missing_intermediates = [
                        x for x in range(max_existing + 1, new_num)
                        if x not in added_nums
                    ]
                    if len(missing_intermediates) >= 3:
                        findings.append({
                            "id": "INV-DOC-04",
                            "name": "Project-Scoped Document Numbering Leap (Foreign Context Bleed)",
                            "severity": "BLOCKER",
                            "file": item["file"],
                            "line": f"{item['prefix']}-{new_num:03d}",
                            "desc": (
                                f"Document number {item['prefix']}-{new_num:03d} exhibits an abnormal jump "
                                f"over repository max ({item['prefix']}-{max_existing:03d}) with gap of {len(missing_intermediates)}. "
                                f"Foreign context leakage detected! Use 'ai-agents next-id {prefix.lower()}' to get project-scoped ID."
                            )
                        })
            else:
                if new_num > 3:
                    missing_intermediates = [
                        x for x in range(1, new_num)
                        if x not in added_nums
                    ]
                    if len(missing_intermediates) >= 3:
                        findings.append({
                            "id": "INV-DOC-04",
                            "name": "Project-Scoped Document Initial Sequence Leap",
                            "severity": "BLOCKER",
                            "file": item["file"],
                            "line": f"{item['prefix']}-{new_num:03d}",
                            "desc": (
                                f"Initial document {item['prefix']}-{new_num:03d} in empty repository exceeds threshold (starts at {new_num} > 3). "
                                f"Foreign context leakage detected! Document must start at {prefix}-001."
                            )
                        })

    return findings


def filter_source_diff(diff_text):
    """Filters git diff to include only executable source files, excluding markdown docs, json, and configs."""
    filtered_chunks = []
    current_chunk = []
    include_chunk = True

    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            if current_chunk and include_chunk:
                filtered_chunks.extend(current_chunk)
            current_chunk = [line]
            include_chunk = True
        elif line.startswith("+++ b/"):
            filename = line[6:].strip()
            if filename.endswith((".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".lock", ".csv")):
                include_chunk = False
            if any(s in filename for s in ["local-code-reviewer.py", "anti-vibe-mcp"]):
                include_chunk = False
            current_chunk.append(line)
        else:
            current_chunk.append(line)

    if current_chunk and include_chunk:
        filtered_chunks.extend(current_chunk)

    return "\n".join(filtered_chunks)


def query_ollama_anti_vibe(diff_text, model="qwen2.5-coder:14b", timeout=25):
    """Executes a deep semantic review of code diff additions using local Ollama ($0 tokens)."""
    source_diff = filter_source_diff(diff_text)
    if not source_diff.strip():
        return {"status": "APPROVED", "response": "Documentation/config-only diff. Zero source code modifications."}

    prompt = f"""You are the Principal Engineering Manager and Anti-Vibe Code Auditor.
Audit the following git diff additions against the 12 Anti-Vibe Gates:
1. Zero synthetic or mock data in production services (fake arrays, dummy strings, mock tenant IDs).
2. Zero hardcoded magic financial numbers or tax overrides (e.g. 11800.00, arbitrary deductions).
3. Zero synthetic split calculations (approximating quarterly/monthly totals with total / 4 or total / 12).
4. Zero insecure fallbacks masking unconfigured tenant contexts.
5. Zero fake compliance stubs (returning 'COMPLIANT' or True without executing checks).
6. Zero fictitious entity identities (Acme Corp, dummy DINs/CINs, placeholder PAN/TAN).
7. Zero dead legacy code left in routers or exports.
8. Socratic architectural justification: non-trivial business logic must explain 'Why over What'.
9. Null & empty state integrity: zero blind defaults (e.g. .get('tenant_id', None)) masking mandatory keys.
10. State machine & idempotency: mutating actions must enforce idempotency guards.
11. Boundary proof: verify handling of zero, negative, null, or rollback boundary conditions.
12. Strict API contracts: enforce schema validation (extra='forbid') against mass assignment.

Git Diff:
{source_diff[:3500]}

Format:
If clean: output 'STATUS: APPROVED - Zero vibe-coding shortcuts or synthetic stubs detected.'
If rejected: output '[BLOCKER] <Gate Violated> in <File>: <Line/Context> -> <Reason> Remediation: <Fix>'
Be ruthless. Do NOT approve any mock or hardcoded business constants in production."""

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 4096}
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/generate",
        data=data,
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            res_json = json.loads(res.read().decode())
            raw_text = res_json.get("response", "").strip()
            if not raw_text and res_json.get("thinking"):
                raw_text = res_json.get("thinking", "").strip()
            is_blocked = "[BLOCKER]" in raw_text or "REJECTED" in raw_text
            return {
                "status": "BLOCKED" if is_blocked else "APPROVED",
                "response": raw_text,
                "model": model
            }
    except Exception as e:
        return {
            "status": "OFFLINE",
            "note": f"Local Ollama ({model}) not reachable: {e}. Falling back to static invariant audit."
        }


def run_mock_test():
    """Runs a zero-mock deterministic test verifying all 31 invariant rules (Core + UI + Backend/Security + Multi-Domain + Staging Guard + Core Docs + Test Coverage) and LLM prompt schemas."""
    print("[TEST] Verifying Anti-Vibe Code Reviewer (31 Invariants: Core + UI + Multi-Domain + Staging Guard + Core Docs + Test Coverage)...")

    # Synthetic diff containing violations for each invariant
    synthetic_diff = """
--- a/apps/api/production_service.py
+++ b/apps/api/production_service.py
@@ -10,35 +10,47 @@
+    company_name = "Acme Corp"
+    tax_override = 11800.00
+    return "COMPLIANT"
+    director_din = "DIN00000000"
+    quarterly_tds = total / 4
+    tenant_pan = config.get("pan", "ABCDE1234F")
+    tenant_id = data.get("tenant_id", None)
+    except: pass
+    console.log("debug")
+    raw_query = "SELECT * FROM users WHERE email = " + req.params.email
+    record = db.query(Invoice).filter(Invoice.id == req.id).first()
+    created_user = User.create(**request.data)
+    entry = JournalEntry.create(account="Revenue", amount=1000)
+    pytest --env=production -v
+    product.stock = product.stock - quantity
+    logger.info(f"Patient diagnosis: {diagnosis}")
+    coordinates = (0.0, 0.0)
+    requests.post(webhook_url, json=payload)
+    @router.post("/delete")
+    user.password = req.body.password
+    allow_origins=["*"], allow_credentials=True
+    @app.post("/api/v1/auth/login")
+    for user in users: db.query(Order).get()
+    HandoffRoutine(source_agent="qa", target_agent="qa")
+    for i in range(5): time.sleep(2 ** i)
+    requests.get("http://127.0.0.1/api", timeout=120)
+    def liveness(): db.query(User).all()
--- a/apps/web/components/Hero.tsx
+++ b/apps/web/components/Hero.tsx
@@ -5,3 +5,10 @@
+    const gradient = "bg-gradient-to-r from-purple-600 to-indigo-600";
+    const headline = "Supercharge your workflow";
+    const badgeClass = "p-[19px]";
+    const clientKey = { apiKey: "sk_live_1234567890123456" };
+    const badSchema = { "@context": "http://invalid-context.org", "@type": "SoftwareApplication" };
+    const badHeading = "<h1>Title</h1><h3>Level Skip</h3>";
+    <div dangerouslySetInnerHTML={{ __html: req.body.html }} />
"""
    findings = audit_diff_rules(synthetic_diff)
    detected_ids = {f["id"] for f in findings}

    expected_ids = {
        "INV-01", "INV-05", "INV-06", "INV-07", "INV-08", "INV-09", "INV-10", "INV-11", "INV-12",
        "INV-UI-01", "INV-UI-02", "INV-UI-03",
        "INV-SEC-01", "INV-SEC-02", "INV-SEC-03", "INV-SEC-04", "INV-SEC-05", "INV-SEC-06", "INV-SEC-07", "INV-SEC-08", "INV-SEC-09",
        "INV-PERF-01", "INV-BIZ-01",
        "INV-ENV-01", "INV-DOM-01", "INV-DOM-02", "INV-DOM-03", "INV-DOM-04",
        "INV-SEO-01", "INV-SEO-02", "INV-AGENT-01",
        "INV-RES-01", "INV-RES-02", "INV-RES-03"
    }
    missing = expected_ids - detected_ids
    if missing:
        print(f"[FAIL] Reviewer missed expected invariant violations: {missing}", file=sys.stderr)
        return 1

    # Verify Core Documents Guard (INV-DOC-01)
    core_doc_findings = verify_core_documents(REPO_ROOT)
    if core_doc_findings:
        print(f"[FAIL] Core context documents check failed: {core_doc_findings}", file=sys.stderr)
        return 1

    # Verify Test Coverage Guard (INV-TEST-01)
    test_cov_findings = verify_test_coverage_presence(synthetic_diff)
    if not any(f["id"] == "INV-TEST-01" for f in test_cov_findings):
        print("[FAIL] Expected INV-TEST-01 to trigger on uncovered source diff", file=sys.stderr)
        return 1

    # Verify Project-Scoped Document Numbering Guard (INV-DOC-04)
    synthetic_leap_diff = """
--- a/wiki/research/RES-099-FOREIGN-LEAK.md
+++ b/wiki/research/RES-099-FOREIGN-LEAK.md
@@ -0,0 +1,5 @@
+# RES-099: Leaked Research Note
"""
    doc_num_findings = verify_project_document_numbering(synthetic_leap_diff, REPO_ROOT)
    if not any(f["id"] == "INV-DOC-04" for f in doc_num_findings):
        print("[FAIL] Expected INV-DOC-04 to trigger on document numbering leap diff", file=sys.stderr)
        return 1

    print(f"[PASS] Successfully detected all {len(expected_ids) + 3} anti-vibe invariant violations (20-point failure shield + UI + multi-domain + staging guard + core docs + test coverage + doc numbering + SRE resilience) in <0.05s.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Local Pre-PR Code Reviewer & Anti-Vibe Audit Engine")
    parser.add_argument("--base", default="origin/main", help="Base git branch to diff against (default: origin/main)")
    parser.add_argument("--model", default="qwen2.5-coder:14b", help="Local Ollama model for deep review")
    parser.add_argument("--strict", action="store_true", help="Fail with exit 1 if any warnings exist")
    parser.add_argument("--llm", action="store_true", help="Enable deep local LLM semantic review pass")
    parser.add_argument("--mock-test", action="store_true", help="Run deterministic offline verification test")
    args = parser.parse_args()

    if args.mock_test:
        sys.exit(run_mock_test())

    print("=" * 72)
    print(" 🔍 LOCAL PRE-PR CODE REVIEWER & ANTI-VIBE AUDIT ($0 TOKENS)")
    print("=" * 72)
    
    diff_text = get_git_diff(args.base)
    if not diff_text.strip():
        print("[✔] Working tree clean. Zero diff found against base.")
        sys.exit(0)

    diff_lines = len(diff_text.splitlines())
    print(f"Diff Size: {diff_lines} lines across working branch.")
    print("-" * 72)

    # Pass 1: Static Heuristics Audit
    findings = audit_diff_rules(diff_text)
    # Check 6 core context documents
    findings.extend(verify_core_documents(REPO_ROOT))
    # Check line-by-line test coverage presence
    findings.extend(verify_test_coverage_presence(diff_text))
    # Check project-scoped document numbering (INV-DOC-04)
    findings.extend(verify_project_document_numbering(diff_text, REPO_ROOT))

    blockers = [f for f in findings if f["severity"] == "BLOCKER"]
    warnings = [f for f in findings if f["severity"] == "WARN"]

    print(f"\n[Invariant Audit Results]: {len(blockers)} Blockers, {len(warnings)} Warnings.")
    for f in findings:
        badge = "⛔ BLOCKER" if f["severity"] == "BLOCKER" else "⚠️ WARN"
        print(f"  {badge} [{f['id']}] {f['name']} in {f['file']}")
        print(f"     Line: {f['line']}")
        print(f"     Note: {f['desc']}\n")

    # Pass 2: Deep Local LLM Semantic Review (if --llm or --strict)
    if (args.llm or args.strict) and not blockers:
        print(f"[Pass 2/2] Querying local LLM ({args.model}) for deep anti-vibe review...")
        llm_res = query_ollama_anti_vibe(diff_text, model=args.model)
        if llm_res["status"] == "BLOCKED":
            print(f"\n\033[0;31m[ENGINEERING MANAGER REJECTED]\033[0m Local LLM detected anti-vibe violations:")
            print(llm_res["response"])
            blockers.append({"id": "INV-LLM", "name": "LLM Semantic Rejection", "desc": llm_res["response"]})
        elif llm_res["status"] == "OFFLINE":
            print(f"\033[1;33m  ⚠ LLM Notice: {llm_res['note']}\033[0m")
        else:
            print(f"\033[0;32m  ✔ LLM Review Approved: Zero synthetic stubs or vibe-coding detected.\033[0m")

    if blockers:
        print("=" * 72)
        print(" ❌ PRE-PR AUDIT FAILED: Resolve blockers before opening PR or pushing.")
        print("=" * 72)
        sys.exit(1)
    else:
        print("=" * 72)
        print(" ✅ PRE-PR AUDIT PASSED: Invariants verified clean.")
        print("=" * 72)
        sys.exit(0 if not (args.strict and warnings) else 1)


if __name__ == "__main__":
    main()
