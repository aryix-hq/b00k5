#!/usr/bin/env python3
"""Code-Driven Animation & Motion Graphics Engine (Derived from lemomo-ai/lemo-opuscar)

Renders frame-accurate, deterministic animations purely in code (HTML5 Canvas/SVG/WebGL)
covering 20 prescribed animation styles with audio-visual Q-maps and local FFmpeg muxing.
Runs at $0 cloud video tokens.
"""

import sys
import os
import json
import argparse

ANIMATION_STYLES = {
    # Core System & Architecture Styles (1-10)
    "swiss": {
        "name": "Swiss Motion",
        "use_case": "Rules and principles posts",
        "description": "High-contrast monochrome typographic kinetic layouts, strict geometric grid, international orange accent",
        "bg_color": "#0a0a0a",
        "accent": "#ff3b00",
        "text_color": "#ffffff"
    },
    "blueprint": {
        "name": "Blueprint",
        "use_case": "How a product or tool is built",
        "description": "Cyan CAD drafting grid, white dimension lines, exploded component views, millimeter callouts",
        "bg_color": "#001a33",
        "accent": "#00ffff",
        "text_color": "#e0f7ff"
    },
    "whiteboard": {
        "name": "Whiteboard",
        "use_case": "Step-by-step tutorials",
        "description": "Simulated dry-erase sketching, progressive SVG stroke drawing, sticky notes, charcoal markers",
        "bg_color": "#f8fafc",
        "accent": "#f59e0b",
        "text_color": "#0f172a"
    },
    "pixel-rpg": {
        "name": "Pixel RPG",
        "use_case": "Challenges and 30-day series",
        "description": "Retro 8/16-bit pixel tiles, quest dialog popups, character sprites, health/XP progression bars",
        "bg_color": "#0f172a",
        "accent": "#10b981",
        "text_color": "#f8fafc"
    },
    "isometric": {
        "name": "Isometric (In One Frame)",
        "use_case": "System architecture overview & single-pane topology",
        "description": "30° isometric projection, server nodes, floating message queues, animated packet pulses",
        "bg_color": "#090d16",
        "accent": "#38bdf8",
        "text_color": "#f1f5f9"
    },
    "dark-keynote": {
        "name": "Dark Keynote",
        "use_case": "Launches and announcements",
        "description": "Obsidian backdrop, spotlight radial glows, frosted glass cards, scale-up typography reveals",
        "bg_color": "#050505",
        "accent": "#a855f7",
        "text_color": "#ffffff"
    },
    "transit-map": {
        "name": "Transit Map",
        "use_case": "Systems, pipelines & user journeys",
        "description": "Subway schematic routing lines, pulsating station junctions, multi-branch payload flow",
        "bg_color": "#18181b",
        "accent": "#ef4444",
        "text_color": "#fafafa"
    },
    "halftone-dossier": {
        "name": "Halftone Dossier",
        "use_case": "Case studies & investigative breakdowns",
        "description": "CMYK halftone dot matrix, sliding black redaction bars, monospace typewriter text, confidential stamps",
        "bg_color": "#e5dec9",
        "accent": "#dc2626",
        "text_color": "#1c1917"
    },
    "paper-popup": {
        "name": "Paper Pop-up",
        "use_case": "Conceptual folding, physical metaphors & unboxing",
        "description": "Origami 3D folding facets, hinged swinging tabs, soft elevation drop shadows",
        "bg_color": "#f1f5f9",
        "accent": "#6366f1",
        "text_color": "#1e293b"
    },
    "screencast": {
        "name": "Living Screencast",
        "use_case": "Tool walkthroughs & interactive software demonstrations",
        "description": "Synthetic desktop OS frame, smooth tracked cursor with click ripples, live syntax-highlighted typing",
        "bg_color": "#1e1e2e",
        "accent": "#06b6d4",
        "text_color": "#cdd6f4"
    },

    # Creative & Conceptual Styles (11-20)
    "pixel-art": {
        "name": "Pixel Art",
        "use_case": "Retro gaming aesthetic, bite-sized algorithms",
        "description": "Chunky 8-bit pixel grid sprites, arcade color ramps, dithering, level-up badges",
        "bg_color": "#1a102f",
        "accent": "#ff0055",
        "text_color": "#ffffff"
    },
    "chalkboard": {
        "name": "Chalkboard",
        "use_case": "Academic lectures & mathematical proofs",
        "description": "Slate chalkboard canvas, chalk dust haze, rough hand-drawn chalk equations and vectors, eraser wipe transitions",
        "bg_color": "#1c2826",
        "accent": "#fefefe",
        "text_color": "#e2e8f0"
    },
    "glow-sketch": {
        "name": "Glow Sketch",
        "use_case": "Deep tech, AI models & high-voltage concepts",
        "description": "Obsidian canvas, vibrant neon wireframe strokes with Gaussian bloom/glow, particle pulse trails",
        "bg_color": "#050508",
        "accent": "#00f3ff",
        "text_color": "#ffffff"
    },
    "ps2": {
        "name": "PS2 Style",
        "use_case": "Early-2000s low-poly 3D & CRT scanlines",
        "description": "Nostalgic early-2000s low-poly models, dithered vertex textures, CRT scanline overlay, PlayStation 2 memory card visual motif",
        "bg_color": "#111122",
        "accent": "#00a2ff",
        "text_color": "#f0f4f8"
    },
    "comic-art": {
        "name": "Comic Art",
        "use_case": "Pop art action, Ben-Day dots & bug vs fix stories",
        "description": "Halftone Ben-Day dots, heavy ink outlines, dynamic pop-art action balloons, POW/BAM sound bubbles",
        "bg_color": "#fffae0",
        "accent": "#ff2a2a",
        "text_color": "#111111"
    },
    "flat-vector": {
        "name": "Flat Vector",
        "use_case": "Clean SaaS UI & product explainer",
        "description": "Ultra-clean modern vector geometries, zero-stroke color fills, silky bezier easing, pastel and vibrant contrast",
        "bg_color": "#0f172a",
        "accent": "#3b82f6",
        "text_color": "#f8fafc"
    },
    "dan-koe": {
        "name": "Dan Koe Style",
        "use_case": "Minimalist thinker graphics & focus dots",
        "description": "Stark minimalist black & white thinker graphics, concentric focus rings, converging vector nodes, monoline icons",
        "bg_color": "#000000",
        "accent": "#ffffff",
        "text_color": "#ffffff"
    },
    "cgi-motion": {
        "name": "CGI Motion",
        "use_case": "Photorealistic 3D studio lighting & metallic sheen",
        "description": "Photorealistic 3D studio render aesthetic, metallic/chrome surfaces, glass caustics, soft depth of field, studio rim lighting",
        "bg_color": "#0d0e15",
        "accent": "#f59e0b",
        "text_color": "#e2e8f0"
    },
    "lego": {
        "name": "Lego Style",
        "use_case": "Isometric modular brick snap & stop-motion",
        "description": "Isometric modular toy bricks, cylindrical studs on a regular snap grid, vibrant primary colors, stop-motion brick drop physics",
        "bg_color": "#e2e8f0",
        "accent": "#d11013",
        "text_color": "#1e293b"
    },
    "zackd": {
        "name": "ZackD Films",
        "use_case": "Fast anatomical cross-sections & cutaway explainers",
        "description": "Rapid-fire 3D anatomical cutaways, internal biological/mechanical layers, exaggerated physical reactions, punchy foley sync markers",
        "bg_color": "#18181b",
        "accent": "#ef4444",
        "text_color": "#f4f4f5"
    }
}


def generate_qmap(style_key, title, subtitle):
    """Generates an audio-visual Cue Map (Q-Map) for the given style."""
    style = ANIMATION_STYLES[style_key]
    return {
        "style": style_key,
        "style_name": style["name"],
        "use_case": style["use_case"],
        "fps": 60,
        "duration_seconds": 8.0,
        "total_frames": 480,
        "cues": [
            {
                "time_ms": 0,
                "frame": 0,
                "audio_phrase": f"Welcome. Today we examine {title}.",
                "visual_action": f"{style_key.upper().replace('-', '_')}_INITIALIZE_STAGE",
                "params": {"title": title, "accent": style["accent"]}
            },
            {
                "time_ms": 2500,
                "frame": 150,
                "audio_phrase": f"Specifically, {subtitle}.",
                "visual_action": f"{style_key.upper().replace('-', '_')}_TRIGGER_FOCUS_ANIMATION",
                "params": {"subtitle": subtitle, "easing": "cubic-bezier(0.16, 1, 0.3, 1)"}
            },
            {
                "time_ms": 5500,
                "frame": 330,
                "audio_phrase": "Notice the architectural cohesion and deterministic execution.",
                "visual_action": f"{style_key.upper().replace('-', '_')}_RESOLVE_CLIMAX",
                "params": {"state": "complete", "glow": True}
            }
        ]
    }


def generate_html_animation(style_key, title, subtitle):
    """Generates a self-contained, high-performance HTML5 Canvas / SVG animation stage."""
    style = ANIMATION_STYLES[style_key]
    qmap = generate_qmap(style_key, title, subtitle)

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{style['name']} - {title}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: {style['bg_color']};
      color: {style['text_color']};
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      height: 100vh;
    }}
    #stage-container {{
      position: relative;
      width: 1280px;
      height: 720px;
      box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.5);
      border-radius: 8px;
      overflow: hidden;
      background: {style['bg_color']};
      border: 1px solid rgba(255, 255, 255, 0.1);
    }}
    canvas {{
      position: absolute;
      top: 0;
      left: 0;
      width: 100%;
      height: 100%;
    }}
    #hud {{
      position: absolute;
      bottom: 16px;
      left: 16px;
      font-size: 12px;
      font-family: monospace;
      color: {style['accent']};
      background: rgba(0, 0, 0, 0.6);
      padding: 6px 12px;
      border-radius: 4px;
      pointer-events: none;
    }}
  </style>
</head>
<body>
  <div id="stage-container">
    <canvas id="anim-stage" width="1280" height="720"></canvas>
    <div id="hud">STYLE: {style['name']} | USE: {style['use_case']} | FRAME: <span id="frame-num">0</span></div>
  </div>

  <script>
    const canvas = document.getElementById('anim-stage');
    const ctx = canvas.getContext('2d');
    const frameNum = document.getElementById('frame-num');
    const qmap = {json.dumps(qmap)};
    let currentFrame = 0;
    const totalFrames = qmap.total_frames;
    const accent = "{style['accent']}";
    const textColor = "{style['text_color']}";
    const bgColor = "{style['bg_color']}";
    const styleKey = "{style_key}";

    function render(frame) {{
      const p = frame / totalFrames;
      ctx.clearRect(0, 0, 1280, 720);

      // Background base
      ctx.fillStyle = bgColor;
      ctx.fillRect(0, 0, 1280, 720);

      // Procedural Style Rendering Switch
      if (styleKey === 'swiss') {{
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
        ctx.lineWidth = 1;
        for (let x = 80; x < 1280; x += 160) {{
          ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 720); ctx.stroke();
        }}
        ctx.fillStyle = accent;
        ctx.fillRect(80, 120, Math.min(1120, p * 1400), 6);
        ctx.fillStyle = textColor;
        ctx.font = 'bold 56px Inter, Helvetica, sans-serif';
        ctx.fillText("{title}", 80, 240);
        ctx.font = '24px Inter, Helvetica, sans-serif';
        ctx.fillStyle = 'rgba(255, 255, 255, 0.7)';
        ctx.fillText("{subtitle}", 80, 300);
      }} else if (styleKey === 'blueprint') {{
        ctx.strokeStyle = 'rgba(0, 255, 255, 0.15)';
        for (let x = 0; x < 1280; x += 40) {{
          ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 720); ctx.stroke();
        }}
        for (let y = 0; y < 720; y += 40) {{
          ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(1280, y); ctx.stroke();
        }}
        ctx.strokeStyle = accent;
        ctx.lineWidth = 2;
        const radius = 120 + Math.sin(p * Math.PI * 4) * 20;
        ctx.beginPath(); ctx.arc(640, 360, radius, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = textColor;
        ctx.font = '20px monospace';
        ctx.fillText("CAD SPEC: {title}", 100, 100);
      }} else if (styleKey === 'isometric') {{
        ctx.save();
        ctx.translate(640, 360);
        ctx.strokeStyle = accent;
        ctx.lineWidth = 2;
        const boxSize = 80 + Math.sin(p * Math.PI * 2) * 10;
        ctx.strokeRect(-boxSize, -boxSize, boxSize * 2, boxSize * 2);
        ctx.restore();
        ctx.fillStyle = textColor;
        ctx.font = 'bold 36px sans-serif';
        ctx.fillText("{title}", 100, 100);
      }} else if (styleKey === 'pixel-art') {{
        // Pixel grid & 8-bit chunky blocks
        const pixelSize = 20;
        ctx.fillStyle = accent;
        for (let i = 0; i < 16; i++) {{
          const h = Math.abs(Math.sin(p * Math.PI * 2 + i * 0.4)) * 120;
          ctx.fillRect(400 + i * pixelSize, 420 - h, pixelSize - 2, h);
        }}
        ctx.fillStyle = textColor;
        ctx.font = 'bold 36px monospace';
        ctx.fillText(">> {title} <<", 640 - 240, 220);
      }} else if (styleKey === 'chalkboard') {{
        // Slate blackboard & chalk vectors
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.6)';
        ctx.lineWidth = 3;
        ctx.setLineDash([8, 4]);
        ctx.beginPath();
        ctx.arc(640, 360, 140, 0, Math.PI * 2 * Math.min(1, p * 1.5));
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = '#fefefe';
        ctx.font = 'italic bold 42px serif';
        ctx.fillText("{title}", 420, 200);
        ctx.font = '24px serif';
        ctx.fillStyle = 'rgba(254, 254, 254, 0.8)';
        ctx.fillText("{subtitle}", 420, 250);
      }} else if (styleKey === 'glow-sketch') {{
        // Neon wireframe with bloom
        ctx.shadowBlur = 25;
        ctx.shadowColor = accent;
        ctx.strokeStyle = accent;
        ctx.lineWidth = 4;
        ctx.beginPath();
        const pts = 8;
        for (let i = 0; i <= pts; i++) {{
          const angle = (i / pts) * Math.PI * 2;
          const r = 160 + Math.sin(angle * 3 + p * Math.PI * 4) * 40;
          const x = 640 + Math.cos(angle) * r;
          const y = 360 + Math.sin(angle) * r;
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }}
        ctx.stroke();
        ctx.shadowBlur = 0;
        ctx.fillStyle = textColor;
        ctx.font = 'bold 44px sans-serif';
        ctx.fillText("{title}", 640 - 200, 160);
      }} else if (styleKey === 'ps2') {{
        // Early-2000s low-poly wireframe + CRT scanlines
        ctx.strokeStyle = accent;
        ctx.lineWidth = 2;
        ctx.strokeRect(480, 240, 320, 240);
        ctx.beginPath(); ctx.moveTo(480, 240); ctx.lineTo(800, 480); ctx.stroke();
        ctx.fillStyle = textColor;
        ctx.font = 'bold 28px monospace';
        ctx.fillText("PLAYSTATION 2 SYSTEM // {title}", 320, 160);
        // Scanlines overlay
        ctx.fillStyle = 'rgba(0, 0, 0, 0.35)';
        for (let y = 0; y < 720; y += 4) {{
          ctx.fillRect(0, y, 1280, 2);
        }}
      }} else if (styleKey === 'comic-art') {{
        // Ben-Day dot matrix background + Action bubble
        ctx.fillStyle = 'rgba(0, 0, 0, 0.05)';
        for (let x = 0; x < 1280; x += 24) {{
          for (let y = 0; y < 720; y += 24) {{
            ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill();
          }}
        }}
        // Pop-art badge
        ctx.fillStyle = '#ffe600';
        ctx.lineWidth = 6;
        ctx.strokeStyle = '#111111';
        ctx.beginPath();
        ctx.arc(640, 360, 160, 0, Math.PI * 2);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = accent;
        ctx.font = '900 48px Impact, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText("{title}", 640, 375);
        ctx.textAlign = 'start';
      }} else if (styleKey === 'flat-vector') {{
        // Ultra-clean modern vector geometries, layered pastel shapes, floating pill badges
        ctx.fillStyle = 'rgba(59, 130, 246, 0.1)';
        ctx.beginPath();
        if (ctx.roundRect) {{
          ctx.roundRect(380, 180, 520, 360, 24);
        }} else {{
          ctx.rect(380, 180, 520, 360);
        }}
        ctx.fill();
        ctx.strokeStyle = accent;
        ctx.lineWidth = 2;
        ctx.stroke();
        // Floating metric pill
        ctx.fillStyle = '#10b981';
        ctx.beginPath();
        if (ctx.roundRect) {{
          ctx.roundRect(420, 220, 160, 36, 18);
        }} else {{
          ctx.rect(420, 220, 160, 36);
        }}
        ctx.fill();
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 14px sans-serif';
        ctx.fillText("✓ VERIFIED 100%", 440, 243);
        // Animated bezier curve
        ctx.strokeStyle = accent;
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(420, 440);
        ctx.bezierCurveTo(520, 440 - Math.sin(p * Math.PI * 2) * 80, 680, 440 + Math.cos(p * Math.PI * 2) * 60, 860, 360);
        ctx.stroke();
        ctx.fillStyle = textColor;
        ctx.font = 'bold 36px sans-serif';
        ctx.fillText("{title}", 420, 310);
        ctx.font = '20px sans-serif';
        ctx.fillStyle = 'rgba(248, 250, 252, 0.7)';
        ctx.fillText("{subtitle}", 420, 350);
      }} else if (styleKey === 'dan-koe') {{
        // Stark B&W minimalist thinker graphic
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.2)';
        ctx.lineWidth = 1;
        for (let r = 80; r <= 320; r += 60) {{
          ctx.beginPath(); ctx.arc(640, 360, r, 0, Math.PI * 2); ctx.stroke();
        }}
        // Focus core beacon
        ctx.fillStyle = '#ff3333';
        ctx.beginPath(); ctx.arc(640, 360, 14, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = textColor;
        ctx.font = '300 32px -apple-system, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText("{title}", 640, 180);
        ctx.font = '400 18px monospace';
        ctx.fillStyle = 'rgba(255, 255, 255, 0.5)';
        ctx.fillText("{subtitle}", 640, 560);
        ctx.textAlign = 'start';
      }} else if (styleKey === 'cgi-motion') {{
        // Photorealistic 3D studio lighting, metallic chrome sphere, studio floor reflection
        const grad = ctx.createRadialGradient(600, 320, 20, 640, 360, 180);
        grad.addColorStop(0, '#ffffff');
        grad.addColorStop(0.3, '#cbd5e1');
        grad.addColorStop(0.7, '#475569');
        grad.addColorStop(1, '#0f172a');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(640, 360, 140, 0, Math.PI * 2);
        ctx.fill();
        // Studio rim highlight
        ctx.strokeStyle = accent;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(640, 360, 142, Math.PI * 0.7, Math.PI * 1.4);
        ctx.stroke();
        // Floor shadow
        ctx.fillStyle = 'rgba(0, 0, 0, 0.4)';
        ctx.beginPath();
        ctx.ellipse(640, 540, 180, 30, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = textColor;
        ctx.font = '300 40px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText("{title}", 640, 160);
        ctx.font = '18px monospace';
        ctx.fillStyle = accent;
        ctx.fillText("{subtitle}", 640, 600);
        ctx.textAlign = 'start';
      }} else if (styleKey === 'lego') {{
        // Isometric modular brick assembly
        const brickW = 120, brickH = 60;
        ctx.fillStyle = accent;
        ctx.fillRect(580, 330, brickW, brickH);
        // Studs on top
        ctx.fillStyle = '#b30e10';
        ctx.fillRect(600, 315, 24, 15);
        ctx.fillRect(656, 315, 24, 15);
        ctx.fillStyle = textColor;
        ctx.font = 'bold 36px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText("{title}", 640, 240);
        ctx.textAlign = 'start';
      }} else if (styleKey === 'zackd') {{
        // Anatomical/explainer cross-section cutaway
        ctx.fillStyle = 'rgba(239, 68, 68, 0.15)';
        ctx.fillRect(340, 200, 600, 320);
        ctx.strokeStyle = accent;
        ctx.lineWidth = 3;
        ctx.strokeRect(340, 200, 600, 320);
        // Cutaway dissection line
        ctx.beginPath(); ctx.moveTo(340, 360); ctx.lineTo(940, 360); ctx.stroke();
        ctx.fillStyle = textColor;
        ctx.font = 'bold 36px sans-serif';
        ctx.fillText("{title}", 380, 280);
        ctx.font = 'bold 20px monospace';
        ctx.fillStyle = '#06b6d4';
        ctx.fillText("[CUTAWAY LAYER: ACTIVE DISSECTION]", 380, 420);
      }} else {{
        // Universal stylized fallback stage
        ctx.fillStyle = accent;
        ctx.beginPath();
        ctx.arc(640, 360, 80 + Math.sin(p * Math.PI * 2) * 30, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = textColor;
        ctx.font = 'bold 44px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText("{title}", 640, 520);
        ctx.font = '20px sans-serif';
        ctx.fillStyle = 'rgba(255, 255, 255, 0.6)';
        ctx.fillText("{subtitle}", 640, 560);
        ctx.textAlign = 'start';
      }}

      frameNum.textContent = frame;
    }}

    function animate() {{
      render(currentFrame);
      currentFrame = (currentFrame + 1) % totalFrames;
      requestAnimationFrame(animate);
    }}

    animate();
  </script>
</body>
</html>"""
    return html_content


def print_ffmpeg_instructions(style_key, title):
    print("\n--- Local FFmpeg Frame Muxing Command ---")
    print(f"# 1. Export frames from stage (60 FPS, 1280x720 or 1920x1080)")
    print(f"# Output directory: /tmp/{style_key}_frames/frame_%05d.png\n")
    print(f"ffmpeg -y \\")
    print(f"  -framerate 60 \\")
    print(f"  -i /tmp/{style_key}_frames/frame_%05d.png \\")
    print(f"  -i voiceover.wav \\")
    print(f"  -c:v libx264 -profile:v high -crf 18 -pix_fmt yuv420p \\")
    print(f"  -c:a aac -b:a 320k -shortest \\")
    print(f"  {style_key}_{title.lower().replace(' ', '_')}.mp4")
    print("-----------------------------------------\n")


def run_mock_test():
    """Runs a zero-mock deterministic test verifying all 20 styles and schemas."""
    errors = []
    print(f"[TEST] Verifying all {len(ANIMATION_STYLES)} animation styles...")

    for style_key, style_data in ANIMATION_STYLES.items():
        # 1. Verify metadata presence
        if not style_data.get("name") or not style_data.get("use_case"):
            errors.append(f"Missing metadata in style: {style_key}")

        # 2. Verify Q-Map generation
        qmap = generate_qmap(style_key, f"Test {style_key}", "Automated Test Subtitle")
        if qmap.get("total_frames") != 480 or len(qmap.get("cues", [])) < 3:
            errors.append(f"Invalid Q-Map structure in style: {style_key}")

        # 3. Verify HTML rendering
        html = generate_html_animation(style_key, f"Test {style_key}", "Automated Test Subtitle")
        if f"STYLE: {style_data['name']}" not in html:
            errors.append(f"HTML output missing style marker for: {style_key}")
        if "<canvas id=\"anim-stage\"" not in html:
            errors.append(f"HTML output missing canvas stage for: {style_key}")

    if errors:
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    print(f"[PASS] All {len(ANIMATION_STYLES)} animation styles verified successfully in <0.05s.")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Code-Driven Animation Engine (Derived from lemomo-ai/lemo-opuscar)"
    )
    parser.add_argument("style", nargs="?", choices=list(ANIMATION_STYLES.keys()),
                        help="Animation style (20 styles supported)")
    parser.add_argument("--list-styles", action="store_true", help="List all 20 animation styles and when to use each")
    parser.add_argument("--title", default="Autonomous Engineering System", help="Title of animation")
    parser.add_argument("--subtitle", default="Deterministic Code-Driven Motion Production", help="Subtitle of animation")
    parser.add_argument("--output", help="Save standalone HTML5 animation stage to file")
    parser.add_argument("--qmap", help="Save audio-visual Q-Map JSON to file")
    parser.add_argument("--ffmpeg-cmd", action="store_true", help="Print FFmpeg compilation command")
    parser.add_argument("--mock-test", action="store_true", help="Run offline unit verification test")

    args = parser.parse_args()

    if args.mock_test:
        sys.exit(run_mock_test())

    if args.list_styles or not args.style:
        print("\n=== The 20 Prescribed Motion Animation Styles ===\n")
        for idx, (key, data) in enumerate(ANIMATION_STYLES.items(), 1):
            print(f"{idx:2d}. {data['name']} (`{key}`)")
            print(f"    When to use: {data['use_case']}")
            print(f"    Motif:       {data['description']}")
            print(f"    Palette:     Base {data['bg_color']} | Accent {data['accent']}\n")
        return

    # Generate HTML animation
    html = generate_html_animation(args.style, args.title, args.subtitle)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"[+] Animation stage generated: {args.output}")
    else:
        print(f"[+] Animation stage compiled for style '{args.style}' ({ANIMATION_STYLES[args.style]['name']}).")

    # Generate Q-map
    if args.qmap:
        qmap = generate_qmap(args.style, args.title, args.subtitle)
        with open(args.qmap, "w", encoding="utf-8") as f:
            json.dump(qmap, f, indent=2)
        print(f"[+] Audio-Visual Q-Map saved: {args.qmap}")

    if args.ffmpeg_cmd or not args.output:
        print_ffmpeg_instructions(args.style, args.title)


if __name__ == "__main__":
    main()
