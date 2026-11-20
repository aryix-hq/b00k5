#!/usr/bin/env python3
"""
bin/agent-transpiler.py - Universal Agent & Skill Transpiler Engine

Transpiles Antigravity/ai-agents subagents and skills into native formats
for Claude Code, Cursor, Windsurf, Aider, and Gemini CLI.

Usage:
  python3 bin/agent-transpiler.py --target claude --output-dir ~/.claude/agents/
  python3 bin/agent-transpiler.py --target cursor --output-dir .cursor/agents/
  python3 bin/agent-transpiler.py --target windsurf --output-dir .
  python3 bin/agent-transpiler.py --target aider --output-dir .
  python3 bin/agent-transpiler.py --target gemini --output-dir .gemini/agents/
  python3 bin/agent-transpiler.py --target all --output-dir dist/transpiled/
  python3 bin/agent-transpiler.py --mock-test
"""

import argparse
import os
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

VERSION = "1.0.0"

# Target Formats Supported
VALID_TARGETS = ["claude", "cursor", "windsurf", "aider", "gemini", "all"]


def parse_frontmatter(content: str) -> Tuple[Dict[str, str], str]:
    """Extracts YAML-style frontmatter and remaining markdown body."""
    meta = {}
    body = content
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", content, re.DOTALL)
    if match:
        raw_yaml = match.group(1)
        body = match.group(2)
        for line in raw_yaml.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip("'\"")
    return meta, body


def load_agents(agents_dir: Path) -> List[Dict[str, any]]:
    """Loads all agent definitions from the agents/ directory."""
    agents = []
    if not agents_dir.exists():
        return agents
    for path in sorted(agents_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(text)
        name = meta.get("name", path.stem)
        desc = meta.get("description", "")
        agents.append({
            "name": name,
            "description": desc,
            "file": path.name,
            "meta": meta,
            "body": body,
            "full_text": text
        })
    return agents


def structure_agent_xml(meta: Dict[str, str], body: str) -> str:
    """
    Transforms agent markdown body into Anthropic Structured XML Delimiter format:
    <agent_identity>, <operating_invariants>, <delegation_rules>, <tool_usage>, <scratchpad>.
    Prevents prompt confusion, system instruction bleed, and injection attacks.
    """
    if "<agent_identity>" in body and "<operating_invariants>" in body:
        return body

    name = meta.get("name", "agent")
    description = meta.get("description", "")
    model = meta.get("model", "flash")
    kind = meta.get("kind", "local")

    lines = body.strip().splitlines()
    intro_lines = []
    invariants_lines = []
    delegation_lines = []
    tool_lines = []

    current_sec = "intro"
    for line in lines:
        header_match = re.match(r"^#{1,3}\s+(.*)$", line)
        if header_match:
            header_title = header_match.group(1).lower()
            if any(k in header_title for k in ["delegat", "handoff", "routing"]):
                current_sec = "delegation"
            elif any(k in header_title for k in ["tool", "mcp", "executable", "command"]):
                current_sec = "tool"
            elif any(k in header_title for k in ["invariant", "mandate", "responsibilit", "guideline", "rule", "standard", "security"]):
                current_sec = "invariants"
            else:
                if current_sec == "intro":
                    current_sec = "intro"
                else:
                    current_sec = "invariants"

        if current_sec == "intro":
            intro_lines.append(line)
        elif current_sec == "invariants":
            invariants_lines.append(line)
        elif current_sec == "delegation":
            delegation_lines.append(line)
        elif current_sec == "tool":
            tool_lines.append(line)

    intro_text = "\n".join(intro_lines).strip()
    invariants_text = "\n".join(invariants_lines).strip()
    delegation_text = "\n".join(delegation_lines).strip()
    tool_text = "\n".join(tool_lines).strip()

    if not delegation_text:
        delegation_text = (
            "## Delegation & Handoff Protocols\n"
            "- Strictly adhere to typed HandoffRoutine contracts (INV-AGENT-01).\n"
            "- Prohibit circular delegation cycles (e.g. Agent A -> Agent B -> Agent A).\n"
            "- Context cards must be scrubbed of credentials and secrets before handoff.\n"
            "- Return execution control to coordinator once subtask is complete."
        )

    if not tool_text:
        tool_text = (
            "## Tool Usage & Execution Guardrails\n"
            "- Use authorized local tools (bin/local-coder.sh, bin/local-cmd.sh) at $0 cloud tokens.\n"
            "- Respect filesystem write sandbox boundaries and directory freezes.\n"
            "- For all tests and seeds, execute exclusively in ephemeral staging (INV-ENV-01)."
        )

    scratchpad_text = (
        "- Systematically decompose requirements into verifiable steps.\n"
        "- Verify compliance with all 20 Anti-Vibe Invariants and the Universal Dummy Name Ban (INV-06).\n"
        "- Maintain flight recording and state validation before emitting final responses."
    )

    xml_output = (
        f"<agent_identity>\n"
        f"Name: {name}\n"
        f"Model Tier: {model}\n"
        f"Execution Mode: {kind}\n"
        f"Description: {description}\n\n"
        f"{intro_text}\n"
        f"</agent_identity>\n\n"
        f"<operating_invariants>\n"
        f"{invariants_text}\n"
        f"</operating_invariants>\n\n"
        f"<delegation_rules>\n"
        f"{delegation_text}\n"
        f"</delegation_rules>\n\n"
        f"<tool_usage>\n"
        f"{tool_text}\n"
        f"</tool_usage>\n\n"
        f"<scratchpad>\n"
        f"{scratchpad_text}\n"
        f"</scratchpad>"
    )
    return xml_output.strip()


def load_skills(skills_dir: Path) -> List[Dict[str, any]]:
    """Loads all skill definitions from the skills/ directory."""
    skills = []
    if not skills_dir.exists():
        return skills
    for path in sorted(skills_dir.glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(text)
        name = meta.get("name", path.parent.name)
        desc = meta.get("description", "")
        skills.append({
            "name": name,
            "description": desc,
            "dir": path.parent.name,
            "meta": meta,
            "body": body,
            "full_text": text
        })
    return skills


def transpile_claude(agents: List[Dict], skills: List[Dict], out_dir: Path) -> int:
    """Exports Claude Code agent files with Anthropic Structured XML Delimiters to out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for agent in agents:
        agent_path = out_dir / f"{agent['name']}.md"
        structured_body = structure_agent_xml(agent['meta'], agent['body'])
        content = (
            f"---\n"
            f"name: {agent['name']}\n"
            f"description: {agent['description']}\n"
            f"---\n\n"
            f"{structured_body}\n"
        )
        agent_path.write_text(content, encoding="utf-8")
        count += 1
    return count


def transpile_cursor(agents: List[Dict], skills: List[Dict], out_dir: Path) -> int:
    """Exports Cursor agents and .cursorrules with structured prompt delimiters."""
    out_dir.mkdir(parents=True, exist_ok=True)
    agents_dir = out_dir / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for agent in agents:
        p = agents_dir / f"{agent['name']}.md"
        structured_body = structure_agent_xml(agent['meta'], agent['body'])
        content = (
            f"---\n"
            f"name: {agent['name']}\n"
            f"description: {agent['description']}\n"
            f"---\n\n"
            f"{structured_body}\n"
        )
        p.write_text(content, encoding="utf-8")
        count += 1

    # Generate unified .cursorrules
    cursorrules_path = out_dir / ".cursorrules"
    lines = [
        "# Cursor Rules - Transpiled from Antigravity Enterprise Engine",
        f"# Total Agents: {len(agents)} | Total Skills: {len(skills)}",
        "# Architecture: Anthropic Structured XML Delimiters (<agent_identity>, <operating_invariants>, <delegation_rules>, <tool_usage>, <scratchpad>)",
        "",
        "## Operating Invariants & Governance",
        "- Strictly follow Rule 1: Protected main branch, all work via feature branches.",
        "- Strictly follow Rule 8: Universal ban on synthetic placeholders. Enforce authentic domain entities.",
        "- Strictly follow Rule 5: Testing and seed data strictly in ephemeral staging.",
        "- Strictly follow Rule 12: Mandatory 6-Core Context Documents (prd.md, architecture.md, rules.md, design.md, tasks.md, memory.md).",
        "- Strictly follow Rule 13: 20-Point Anti-Vibe Failure Shield & Line-by-Line E2E Coverage Mandate.",
        "- Strictly follow INV-AGENT-01: Typed Agent Handoff Routines & DAG Acyclicity (zero circular delegation).",
        "",
        "## Core Project Context Files",
        "- `prd.md`: Product requirements, user flows, and acceptance criteria.",
        "- `architecture.md`: System topology, database schema, caching, and API contracts.",
        "- `rules.md`: Coding invariants, security constraints, and PR checklist.",
        "- `design.md`: UI/UX design tokens, dark mode palette, and component states.",
        "- `tasks.md`: Sprint tasks, in-progress items, and Definition of Done.",
        "- `memory.md`: Project decisions, verified tech stack versions, and anti-patterns.",
        "",
        "## Available Agent Personas (Structured XML Prompts)",
    ]
    for agent in agents:
        lines.append(f"- `@{agent['name']}`: {agent['description']}")
    lines.append("")
    lines.append("## Available Domain Skills")
    for skill in skills:
        lines.append(f"- `{skill['name']}`: {skill['description']}")
    lines.append("")
    cursorrules_path.write_text("\n".join(lines), encoding="utf-8")
    count += 1
    return count


def transpile_windsurf(agents: List[Dict], skills: List[Dict], out_dir: Path) -> int:
    """Exports Windsurf .windsurfrules."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rules_path = out_dir / ".windsurfrules"
    lines = [
        "# Windsurf Rules - Transpiled from Antigravity Enterprise Engine",
        f"# Total Agents: {len(agents)} | Total Skills: {len(skills)}",
        "# Architecture: Anthropic Structured XML Delimiters (<agent_identity>, <operating_invariants>, <delegation_rules>, <tool_usage>, <scratchpad>)",
        "",
        "## Core System Invariants",
        "1. Never use fictional placeholder names; enforce authentic domain models.",
        "2. All database mutations and testing must run in ephemeral staging environments.",
        "3. Zero untested direct commits to main; use Pull Requests with rigorous reviews.",
        "4. Enforce the 6-Core Context Documents (prd.md, architecture.md, rules.md, design.md, tasks.md, memory.md).",
        "5. Enforce 20-Point Anti-Vibe Failure Shield and 100% line-by-line E2E test coverage.",
        "6. Enforce INV-AGENT-01: Typed Agent Handoff Routines & DAG Acyclicity (zero circular delegation).",
        "",
        "## Agent Roles & Specialties",
    ]
    for agent in agents:
        lines.append(f"### {agent['name']}")
        lines.append(f"Description: {agent['description']}")
        lines.append("")
    lines.append("## Available Domain Skills")
    for skill in skills:
        lines.append(f"- `{skill['name']}`: {skill['description']}")
    lines.append("")
    rules_path.write_text("\n".join(lines), encoding="utf-8")
    return 1


def transpile_aider(agents: List[Dict], skills: List[Dict], out_dir: Path) -> int:
    """Exports Aider .aider.conventions.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    conv_path = out_dir / ".aider.conventions.md"
    lines = [
        "# Aider Conventions - Transpiled from Antigravity Enterprise Engine",
        "",
        "## Code & Engineering Invariants",
        "- Zero fictional placeholder names: Always use domain-authentic entity names.",
        "- Mandatory ephemeral staging for testing; never run tests on production databases.",
        "- Stateless compute tiers: All session and relational state externalized.",
        "- Mandatory 6-Core Context Documents: prd.md, architecture.md, rules.md, design.md, tasks.md, memory.md.",
        "- 20-Point Anti-Vibe Failure Shield: Mandatory line-by-line test coverage for new logic.",
        "- Enforce INV-AGENT-01: Typed Agent Handoff Routines & DAG Acyclicity (zero circular delegation).",
        "",
        "## Active Subagents (Structured XML Prompts)",
    ]
    for agent in agents:
        lines.append(f"- **{agent['name']}**: {agent['description']}")
    lines.append("")
    lines.append("## Available Domain Skills")
    for skill in skills:
        lines.append(f"- `{skill['name']}`: {skill['description']}")
    lines.append("")
    conv_path.write_text("\n".join(lines), encoding="utf-8")
    return 1


def transpile_gemini(agents: List[Dict], skills: List[Dict], out_dir: Path) -> int:
    """Exports Gemini CLI agent definitions to .gemini/agents/ with structured XML delimiters."""
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for agent in agents:
        agent_path = out_dir / f"{agent['name']}.md"
        structured_body = structure_agent_xml(agent['meta'], agent['body'])
        content = (
            f"# Gemini CLI Agent: {agent['name']}\n\n"
            f"> {agent['description']}\n\n"
            f"{structured_body}\n"
        )
        agent_path.write_text(content, encoding="utf-8")
        count += 1
    return count


def run_transpiler(target: str, source_dir: Path, output_dir: Path) -> Dict[str, int]:
    """Orchestrates transpilation across specified target(s)."""
    agents_dir = source_dir / "agents"
    skills_dir = source_dir / "skills"

    agents = load_agents(agents_dir)
    skills = load_skills(skills_dir)

    results = {}
    if target == "claude" or target == "all":
        out = output_dir / "claude" if target == "all" else output_dir
        results["claude"] = transpile_claude(agents, skills, out)

    if target == "cursor" or target == "all":
        out = output_dir / "cursor" if target == "all" else output_dir
        results["cursor"] = transpile_cursor(agents, skills, out)

    if target == "windsurf" or target == "all":
        out = output_dir / "windsurf" if target == "all" else output_dir
        results["windsurf"] = transpile_windsurf(agents, skills, out)

    if target == "aider" or target == "all":
        out = output_dir / "aider" if target == "all" else output_dir
        results["aider"] = transpile_aider(agents, skills, out)

    if target == "gemini" or target == "all":
        out = output_dir / "gemini" if target == "all" else output_dir
        results["gemini"] = transpile_gemini(agents, skills, out)

    return results


def run_mock_test() -> int:
    """Executes deterministic self-test suite for CI/CD and local LLM harness."""
    import tempfile
    start_time = time.time()
    print("=== Running Agent Transpiler Mock Test Suite ===")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        source_dir = tmp_path / "source"
        agents_dir = source_dir / "agents"
        skills_dir = source_dir / "skills"
        agents_dir.mkdir(parents=True)
        skills_dir.mkdir(parents=True)

        # Create authentic test agents
        (agents_dir / "paid-media-strategist.md").write_text(
            "---\nname: paid-media-strategist\ndescription: Paid media strategist.\n---\n# Paid Media\nBody content.",
            encoding="utf-8"
        )
        (agents_dir / "deal-strategist.md").write_text(
            "---\nname: deal-strategist\ndescription: Enterprise B2B deal strategist.\n---\n# Deal Strategist\nBody content.",
            encoding="utf-8"
        )

        # Create authentic test skill
        skill_dir = skills_dir / "sales-meddpicc"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\nname: sales-meddpicc\ndescription: Enterprise MEDDPICC qualification skill.\n---\n# MEDDPICC\nSkill body.",
            encoding="utf-8"
        )

        # Execute transpilation for all targets
        dist_dir = tmp_path / "dist"
        results = run_transpiler("all", source_dir, dist_dir)

        # Assertions
        assert "claude" in results and results["claude"] == 2, f"Claude count failed: {results}"
        assert "cursor" in results and results["cursor"] >= 2, f"Cursor count failed: {results}"
        assert "windsurf" in results and results["windsurf"] == 1, f"Windsurf count failed: {results}"
        assert "aider" in results and results["aider"] == 1, f"Aider count failed: {results}"
        assert "gemini" in results and results["gemini"] == 2, f"Gemini count failed: {results}"

        # Verify files on disk
        claude_file = dist_dir / "claude" / "paid-media-strategist.md"
        assert claude_file.exists(), "Claude file missing"
        claude_content = claude_file.read_text(encoding="utf-8")
        assert "<agent_identity>" in claude_content, "Claude file missing <agent_identity>"
        assert "<operating_invariants>" in claude_content, "Claude file missing <operating_invariants>"
        assert "<delegation_rules>" in claude_content, "Claude file missing <delegation_rules>"
        assert "<tool_usage>" in claude_content, "Claude file missing <tool_usage>"
        assert "<scratchpad>" in claude_content, "Claude file missing <scratchpad>"

        cursor_agent = dist_dir / "cursor" / "agents" / "deal-strategist.md"
        assert cursor_agent.exists(), "Cursor agent file missing"
        cursor_content = cursor_agent.read_text(encoding="utf-8")
        assert "<agent_identity>" in cursor_content, "Cursor agent missing <agent_identity>"

        gemini_file = dist_dir / "gemini" / "deal-strategist.md"
        assert gemini_file.exists(), "Gemini file missing"
        gemini_content = gemini_file.read_text(encoding="utf-8")
        assert "<agent_identity>" in gemini_content, "Gemini file missing <agent_identity>"
        assert "<operating_invariants>" in gemini_content, "Gemini file missing <operating_invariants>"

        assert (dist_dir / "cursor" / ".cursorrules").exists(), "Cursor rules missing"
        assert (dist_dir / "windsurf" / ".windsurfrules").exists(), "Windsurf rules missing"
        assert (dist_dir / "aider" / ".aider.conventions.md").exists(), "Aider conventions missing"

    elapsed_ms = (time.time() - start_time) * 1000.0
    print(f"✓ All 5 target formats verified successfully in {elapsed_ms:.2f}ms (<50ms target)")
    print("✓ Certified Working Engine: PASSED (Exit code 0)")
    return 0


def main():
    parser = argparse.ArgumentParser(description=f"Universal Agent Transpiler Engine v{VERSION}")
    parser.add_argument("--target", choices=VALID_TARGETS, default="all", help="Target IDE / platform format")
    parser.add_argument("--source-dir", default=".", help="Root directory containing agents/ and skills/")
    parser.add_argument("--output-dir", default="build/transpiled", help="Destination directory for transpiled files")
    parser.add_argument("--mock-test", action="store_true", help="Run deterministic self-test suite")
    parser.add_argument("--version", action="version", version=f"agent-transpiler.py v{VERSION}")

    args = parser.parse_args()

    if args.mock_test:
        sys.exit(run_mock_test())

    source_dir = Path(args.source_dir).resolve()
    output_dir = Path(args.output_dir).resolve()

    start_time = time.time()
    results = run_transpiler(args.target, source_dir, output_dir)
    elapsed_ms = (time.time() - start_time) * 1000.0

    print(f"Transpilation completed in {elapsed_ms:.2f}ms to {output_dir}")
    for target, count in results.items():
        print(f"  - {target}: {count} artifacts generated")
    sys.exit(0)


if __name__ == "__main__":
    main()
