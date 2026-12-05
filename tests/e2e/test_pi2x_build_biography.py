import asyncio
import importlib.util
import json
import shutil
import uuid
from pathlib import Path

import pytest

from pi2x.core.engine import AgentEngine
from pi2x.core.orchestrator import Orchestrator
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / "agents"


PLAN = {
    "summary": "Build and verify the PI²: X biography website.",
    "requirements": [{
        "id": "REQ-WEB-01",
        "statement": "The PI²: X biography page has a complete responsive presentation and passes desktop/mobile browser verification.",
        "acceptance_criteria": ["The page loads without horizontal overflow.", "The evidence and architecture sections are visible."],
        "verification": "Run the isolated Chromium biography test and inspect screenshots/overflow assertions.",
    }],
    "tasks": [
        {
            "id": "T-WEB-IMPLEMENT",
            "agent": "frontend_engineer",
            "title": "Build biography interface",
            "description": "Redesign the biography page, its responsive stylesheet, and copy interaction.",
            "requirement_ids": ["REQ-WEB-01"],
            "acceptance_criteria": ["All primary sections render and the layout is responsive."],
            "depends_on": [],
            "files": ["website/index.html", "website/styles.css", "website/script.js"],
            "verification": "Inspect diffs and run Chromium smoke tests.",
        },
        {
            "id": "T-WEB-TEST",
            "agent": "e2e_test_engineer",
            "title": "Verify desktop and mobile page",
            "description": "Run the biography browser test at desktop and mobile widths.",
            "requirement_ids": ["REQ-WEB-01"],
            "acceptance_criteria": ["Desktop/mobile overflow checks pass and evidence cards render."],
            "depends_on": ["T-WEB-IMPLEMENT"],
            "files": ["tests/e2e/test_biography_page.py"],
            "verification": "python -m pytest -q tests/e2e/test_biography_page.py",
        },
        {
            "id": "T-WEB-REVIEW",
            "agent": "code_reviewer",
            "title": "Review biography implementation",
            "description": "Review responsive behavior, content accuracy, and test evidence.",
            "requirement_ids": ["REQ-WEB-01"],
            "acceptance_criteria": ["No visible implementation issue remains."],
            "depends_on": ["T-WEB-IMPLEMENT", "T-WEB-TEST"],
            "files": [],
            "verification": "Inspect changed files and browser evidence.",
        },
    ],
}


HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#10110f">
  <title>PI²: X — Biography</title>
  <meta name="description" content="The verified biography of PI²: X, a local-first engineering intelligence platform.">
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <header class="site-header">
    <a class="wordmark" href="#top" aria-label="PI²: X home">
      <span class="wordmark-mark">M</span>
      <span>PI²: X</span>
    </a>
    <nav aria-label="Primary navigation">
      <a href="#story">Story</a>
      <a href="#system">System</a>
      <a href="#evolution">Evolution</a>
      <a href="#record">Record</a>
    </nav>
    <button class="header-action" id="copy-command" type="button" data-command="pi2x evolution benchmark selftest">
      Copy benchmark <span aria-hidden="true">↗</span>
    </button>
  </header>

  <main id="top">
    <section class="hero" aria-labelledby="hero-title">
      <div class="hero-copy">
        <p class="eyebrow"><span class="status-light"></span> Local-first engineering intelligence</p>
        <h1 id="hero-title">PI²: X</h1>
        <p class="hero-lede">PI²: X turns a project objective into bounded planning, specialist execution, persistent memory, and independently readable evidence.</p>
        <div class="hero-actions">
          <a class="button button-light" href="#system">Explore the system <span aria-hidden="true">↓</span></a>
          <a class="button button-outline" href="#record">View the record <span aria-hidden="true">↘</span></a>
        </div>
      </div>

      <aside class="system-card" aria-label="PI²: X workflow preview">
        <div class="system-card-bar">
          <div class="window-dots" aria-hidden="true"><span></span><span></span><span></span></div>
          <span>pi2x / active session</span>
          <span class="live-state">READY</span>
        </div>
        <div class="system-card-body">
          <div class="session-meta"><span>Objective</span><strong>Repair · verify · explain</strong></div>
          <div class="stage-row">
            <article><span>01</span><strong>Plan</strong><small>requirements</small></article>
            <article><span>02</span><strong>Build</strong><small>specialists</small></article>
            <article><span>03</span><strong>Verify</strong><small>evidence</small></article>
          </div>
          <div class="result-line">
            <span class="result-check">✓</span>
            <div><strong>Evidence first</strong><small>no completion claim without a recorded gate</small></div>
          </div>
        </div>
      </aside>
    </section>

    <section class="fact-strip" aria-label="Project facts">
      <article><strong>62</strong><span>specialist roles</span></article>
      <article><strong>8</strong><span>core benchmark cases</span></article>
      <article><strong>302</strong><span>tests passed locally</span></article>
      <article><strong>4</strong><span>primary tool boundaries</span></article>
    </section>

    <section class="story section" id="story">
      <p class="section-label">01 / Biography</p>
      <div class="story-grid">
        <h2>Intelligence with a<br><em>paper trail.</em></h2>
        <div class="story-copy">
          <p>PI²: X began around a simple problem: agent claims are easy to produce and expensive to trust. Its architecture separates planning, execution, review, and verification, so work can be inspected rather than taken on faith.</p>
          <p>It keeps project memory, checkpoints, work history, permissions, and evidence in the local workspace. Providers supply reasoning; PI²: X retains the operating record.</p>
        </div>
      </div>
    </section>

    <section class="system section" id="system">
      <p class="section-label">02 / Operating system</p>
      <h2>One objective.<br>Four kinds of work.</h2>
      <div class="stage-grid">
        <article><span>01</span><h3>Understand</h3><p>Inspect files, requirements, repository structure, and existing tests before changing the system.</p></article>
        <article><span>02</span><h3>Plan</h3><p>Create a bounded task graph with explicit dependencies and mapped acceptance criteria.</p></article>
        <article><span>03</span><h3>Execute</h3><p>Use named specialists and permission-gated tools to implement and test the assigned work.</p></article>
        <article><span>04</span><h3>Verify</h3><p>Report objective evidence, preserve uncertainty, and keep release status separate from task claims.</p></article>
      </div>
    </section>

    <section class="capabilities section">
      <p class="section-label">03 / Capabilities</p>
      <div class="capability-grid">
        <article><span>Memory</span><h3>Useful context, not an entire database.</h3><p>SQLite, FTS5, optional local embeddings, status distinctions, provenance, retrieval feedback, backup, and bounded context.</p></article>
        <article><span>Safety</span><h3>Consent travels with action.</h3><p>Separate gates cover writes, commands, desktop automation, browser automation, and external MCP tools.</p></article>
        <article><span>Recovery</span><h3>Interrupted work remains work.</h3><p>Checkpoints preserve pending tasks, evidence, budgets, and recovery handoffs across restarts.</p></article>
        <article><span>Evolution</span><h3>Change through measured experiments.</h3><p>Proposal states, isolated experiments, benchmark baselines, snapshots, rollback, and human promotion gates.</p></article>
      </div>
    </section>

    <section class="section evolution" id="evolution">
      <p class="section-label">04 / Evolution loop</p>
      <h2>Earn the next capability.</h2>
      <ol class="evolution-list">
        <li><span>01</span><strong>Observe</strong><small>capture work and outcomes</small></li>
        <li><span>02</span><strong>Hypothesize</strong><small>propose a measurable improvement</small></li>
        <li><span>03</span><strong>Experiment</strong><small>work inside a sandbox</small></li>
        <li><span>04</span><strong>Compare</strong><small>measure stable baselines</small></li>
        <li><span>05</span><strong>Promote</strong><small>require evidence and consent</small></li>
        <li><span>06</span><strong>Rollback</strong><small>preserve the last good version</small></li>
      </ol>
    </section>

    <section class="section record" id="record">
      <p class="section-label">05 / Current record</p>
      <h2>What the project has proven locally.</h2>
      <div class="proof-grid">
        <article><p>Latest local suite</p><strong>302</strong><span>passed · 5 optional skips</span></article>
        <article><p>Browser suite</p><strong>13</strong><span>Playwright and E2E checks</span></article>
        <article><p>Provider-free self-test</p><strong>8 / 8</strong><span>core cases passed</span></article>
      </div>
      <div class="boundary-note"><strong>Evidence boundary</strong><p>Latest local runs: 302 passed and 5 optional skips on macOS Python 3.11–3.14; 15 browser tests passed separately under Python 3.11. This does not certify Windows/Linux live providers, external MCP servers, or desktop workflow compatibility; confirm passing CI before release.</p></div>
    </section>

    <section class="closing" id="prove-it">
      <p class="section-label">The long view</p>
      <h2>More capable through measured change.</h2>
      <a class="button button-light" href="#top">Return to the beginning <span aria-hidden="true">↑</span></a>
    </section>
  </main>

  <footer>
    <span>PI²: X / 1.0.0</span>
    <span>Local · provider-neutral · evidence-led</span>
  </footer>
  <script src="script.js"></script>
</body>
</html>
"""


CSS = """:root {
  --ink: #10110f;
  --ink-2: #181916;
  --paper: #eeeae0;
  --paper-2: #d8d2c4;
  --muted: #969488;
  --line: #34352f;
  --line-light: #cbc4b4;
  --orange: #ef6545;
  --green: #9ebd77;
  --serif: "Iowan Old Style", "Palatino Linotype", Georgia, serif;
  --mono: "Cascadia Mono", "Cascadia Code", Consolas, monospace;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body { margin: 0; background: var(--ink); color: var(--paper); font-family: var(--mono); }
a { color: inherit; text-decoration: none; }
button { font: inherit; }

.site-header {
  position: sticky; top: 0; z-index: 20; height: 64px;
  display: grid; grid-template-columns: 230px 1fr 230px; align-items: center;
  border-bottom: 1px solid var(--line); background: rgba(16,17,15,.96);
}
.wordmark { height: 64px; display: flex; align-items: center; gap: 10px; padding: 0 22px; border-right: 1px solid var(--line); font-size: 13px; font-weight: 800; }
.wordmark-mark { width: 28px; height: 28px; display: grid; place-items: center; border: 1px solid var(--paper); background: var(--paper); color: var(--ink); font-family: var(--serif); }
.site-header nav { display: flex; justify-content: center; gap: 28px; color: var(--paper-2); font-size: 11px; }
.site-header nav a:hover { color: white; }
.header-action { height: 64px; border: 0; border-left: 1px solid var(--line); background: transparent; color: var(--paper); cursor: pointer; font-size: 11px; }
.header-action:hover { background: var(--paper); color: var(--ink); }

.hero {
  min-height: calc(100vh - 64px); display: grid; grid-template-columns: minmax(320px,.86fr) minmax(420px,1.14fr);
  align-items: center; gap: 52px; padding: 50px 5.5vw 72px; border-bottom: 1px solid var(--line);
  background-image: linear-gradient(rgba(238,234,224,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(238,234,224,.035) 1px, transparent 1px); background-size: 44px 44px;
}
.eyebrow,.section-label { margin: 0 0 18px; color: var(--muted); font-size: 10px; text-transform: uppercase; }
.status-light { width: 7px; height: 7px; display: inline-block; margin-right: 8px; border-radius: 50%; background: var(--green); box-shadow: 0 0 12px rgba(158,189,119,.7); }
.hero h1 { margin: 0; font-family: var(--serif); font-size: clamp(68px,8.5vw,138px); line-height:.82; letter-spacing:-.02em; font-weight:500; }
.hero h1 em { color: var(--orange); font-weight:500; }
.hero-lede { max-width: 610px; margin:30px 0 0; font-family:var(--serif); font-size:clamp(24px,2.2vw,36px); line-height:1.14; }
.hero-actions { display:flex; gap:10px; margin-top:34px; }
.button { min-height:44px; display:inline-flex; align-items:center; justify-content:space-between; gap:24px; padding:0 14px; border:1px solid var(--line-light); border-radius:4px; font-size:11px; }
.button-light { background:var(--paper); color:var(--ink); border-color:var(--paper); }
.button-light:hover { background:var(--orange); border-color:var(--orange); color:white; }
.button-outline:hover { border-color:var(--paper); }

.system-card { width:100%; max-width:680px; justify-self:end; border:1px solid var(--line); border-radius:6px; overflow:hidden; box-shadow:18px 18px 0 rgba(238,234,224,.035); }
.system-card-bar { height:42px; display:grid; grid-template-columns:100px 1fr auto; align-items:center; padding:0 14px; border-bottom:1px solid var(--line); color:var(--muted); font-size:10px; }
.window-dots { display:flex; gap:6px; }.window-dots span{width:7px;height:7px;border-radius:50%;background:#77766f}.window-dots span:first-child{background:var(--orange)}
.live-state { color:var(--green); }
.system-card-body { min-height:390px; padding:24px; background:#151613; }
.session-meta { display:flex; gap:14px; font-size:11px; }.session-meta span{color:var(--muted)}
.stage-row { display:grid; grid-template-columns:repeat(3,1fr); margin-top:44px; border:1px solid var(--line); }.stage-row article{min-height:112px;padding:14px;border-right:1px solid var(--line)}.stage-row article:last-child{border-right:none}.stage-row span{display:block;color:var(--orange);font-size:10px}.stage-row strong{display:block;margin-top:28px;font-family:var(--serif);font-size:21px}.stage-row small{display:block;margin-top:5px;color:var(--muted)}
.result-line { display:flex; align-items:center; gap:12px; margin-top:28px; border:1px solid #59614f; padding:14px }.result-check{width:30px;height:30px;display:grid;place-items:center;border:1px solid var(--green);color:var(--green)}.result-line strong{display:block;font-size:11px}.result-line small{display:block;margin-top:5px;color:var(--muted)}

.fact-strip { display:grid; grid-template-columns:repeat(4,1fr); min-height:118px; background:var(--paper); color:var(--ink); border-bottom:1px solid var(--ink); }.fact-strip article{display:flex;flex-direction:column;justify-content:center;padding:22px;border-right:1px solid var(--line-light)}.fact-strip article:last-child{border-right:none}.fact-strip strong{font-family:var(--serif);font-size:clamp(38px,5vw,68px);line-height:.9}.fact-strip span{margin-top:10px;font-size:10px}
.section { padding:90px 5.5vw; border-bottom:1px solid var(--line); }
.section-label { color:var(--muted); }
.section h2 { margin:0 0 44px; font-family:var(--serif); font-size:clamp(44px,6vw,76px); line-height:.96; font-weight:500; }
.story-grid { display:grid; grid-template-columns:1fr 1fr; gap:48px; }.story-grid h2 em{color:var(--orange);font-weight:500}.story-copy{max-width:620px;color:var(--paper-2);font-size:15px;line-height:1.7}.story-copy p{margin-top:0}
.system { background:var(--paper); color:var(--ink); }.system .section-label{color:#68655b}.stage-grid{display:grid;grid-template-columns:repeat(4,1fr);border-top:1px solid var(--line-light);border-bottom:1px solid var(--line-light)}.stage-grid article{min-height:250px;padding:20px;border-right:1px solid var(--line-light)}.stage-grid article:last-child{border-right:none}.stage-grid span{color:var(--orange);font-size:10px}.stage-grid h3{margin:48px 0 12px;font-family:var(--serif);font-size:28px}.stage-grid p{color:#68655b;font-size:12px;line-height:1.55}
.capabilities{background:#151613}.capability-grid{display:grid;grid-template-columns:repeat(2,1fr);border-top:1px solid var(--line)}.capability-grid article{min-height:280px;padding:24px;border-right:1px solid var(--line);border-bottom:1px solid var(--line)}.capability-grid article:nth-child(2n){border-right:none}.capability-grid article>span{color:var(--orange);font-size:10px;text-transform:uppercase}.capability-grid h3{max-width:500px;margin:48px 0 14px;font-family:var(--serif);font-size:32px}.capability-grid p{max-width:540px;color:var(--paper-2);line-height:1.55;font-size:13px}
.evolution{background:var(--paper);color:var(--ink)}.evolution .section-label{color:#68655b}.evolution-list{list-style:none;margin:0;padding:0;border-top:1px solid var(--line-light)}.evolution-list li{min-height:78px;display:grid;grid-template-columns:64px 170px 1fr;align-items:center;border-bottom:1px solid var(--line-light)}.evolution-list li>span{color:var(--orange);font-size:10px}.evolution-list strong{font-family:var(--serif);font-size:22px}.evolution-list small{color:#68655b}
.record{background:#151613}.proof-grid{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid var(--line)}.proof-grid article{min-height:210px;display:flex;flex-direction:column;justify-content:space-between;padding:20px;border-right:1px solid var(--line)}.proof-grid article:last-child{border-right:none}.proof-grid p{margin:0;color:var(--muted);font-size:10px;text-transform:uppercase}.proof-grid strong{font-family:var(--serif);font-size:72px;line-height:1}.proof-grid span{color:var(--paper-2);font-size:11px}.boundary-note{display:grid;grid-template-columns:180px 1fr;gap:20px;margin-top:24px;border-top:1px solid var(--line);padding-top:18px}.boundary-note p{margin:0;color:var(--muted);font-size:11px;line-height:1.6}
.closing{min-height:470px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start;padding:72px 5.5vw;background:var(--orange);color:white}.closing h2{max-width:1050px;margin:0 0 34px;font-family:var(--serif);font-size:clamp(52px,8vw,104px);line-height:.92}.closing .button-light{background:var(--ink);border-color:var(--ink);color:var(--paper)}
footer{min-height:72px;display:flex;align-items:center;justify-content:space-between;padding:0 22px;border-top:1px solid var(--line);color:var(--muted);font-size:10px}

@media (max-width:900px){.site-header{grid-template-columns:170px 1fr}.site-header nav{display:none}.header-action{padding:0 14px}.hero{grid-template-columns:1fr;min-height:auto}.system-card{justify-self:start}.fact-strip{grid-template-columns:repeat(2,1fr)}.fact-strip article:nth-child(2){border-right:none}.story-grid{grid-template-columns:1fr}.stage-grid{grid-template-columns:repeat(2,1fr)}.stage-grid article:nth-child(2){border-right:none}.stage-grid article:nth-child(-n+2){border-bottom:1px solid var(--line-light)}}
@media (max-width:620px){.site-header{grid-template-columns:1fr 150px}.wordmark{padding:0 12px}.header-action{padding:0 12px}.hero{padding:42px 18px 62px;gap:36px}.hero h1{font-size:56px}.hero-lede{font-size:24px}.hero-actions{flex-direction:column}.button{width:100%}.system-card{max-width:none}.stage-row{grid-template-columns:1fr}.stage-row article{min-height:82px;border-right:none;border-bottom:1px solid var(--line)}.stage-row article:last-child{border-bottom:none}.fact-strip{grid-template-columns:1fr 1fr}.fact-strip article{min-height:100px;padding:16px}.section{padding:64px 18px}.section h2{font-size:42px}.stage-grid{grid-template-columns:1fr}.stage-grid article{border-right:none}.capability-grid{grid-template-columns:1fr}.capability-grid article{border-right:none}.evolution-list li{grid-template-columns:48px 120px 1fr}.proof-grid{grid-template-columns:1fr}.proof-grid article{min-height:180px;border-right:none;border-bottom:1px solid var(--line)}.proof-grid article:last-child{border-bottom:none}.boundary-note{grid-template-columns:1fr}.closing{min-height:420px;padding:58px 18px}.closing h2{font-size:48px}footer{height:auto;min-height:72px;flex-direction:column;align-items:flex-start;justify-content:center;gap:5px}}
"""


JS = """const copyButton = document.querySelector('#copy-command');
if (copyButton) {
  copyButton.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(copyButton.dataset.command);
      copyButton.textContent = 'Copied · run it locally';
      setTimeout(() => { copyButton.innerHTML = 'Copy benchmark <span aria-hidden="true">↗</span>'; }, 1800);
    } catch (_error) {
      copyButton.textContent = 'Copy unavailable';
    }
  });
}

const links = [...document.querySelectorAll('.site-header nav a')];
const sections = [...document.querySelectorAll('main section[id]')];
if ('IntersectionObserver' in window) {
  const observer = new IntersectionObserver(entries => {
    const visible = entries.filter(entry => entry.isIntersecting).sort((a,b) => b.intersectionRatio-a.intersectionRatio)[0];
    if (!visible) return;
    links.forEach(link => { link.style.color = link.getAttribute('href') === `#${visible.target.id}` ? '#eeeae0' : ''; });
  }, {threshold:[.25,.5], rootMargin:'-20% 0px -55%'});
  sections.forEach(section => observer.observe(section));
}
"""


def tool_call(call_id, name, arguments):
    return {"tool_calls": [{
        "id": call_id,
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }]}


class BiographyProvider:
    def __init__(self):
        self.steps = [
            {"content": json.dumps(PLAN)},
            tool_call("read-html", "workspace_read", {"path": "website/index.html"}),
            tool_call("preview-html", "workspace_preview_write", {"path": "website/index.html", "content": HTML, "requirement_id": "REQ-WEB-01"}),
            tool_call("write-html", "workspace_write", {"path": "website/index.html", "content": HTML, "requirement_id": "REQ-WEB-01"}),
            tool_call("read-css", "workspace_read", {"path": "website/styles.css"}),
            tool_call("preview-css", "workspace_preview_write", {"path": "website/styles.css", "content": CSS, "requirement_id": "REQ-WEB-01"}),
            tool_call("write-css", "workspace_write", {"path": "website/styles.css", "content": CSS, "requirement_id": "REQ-WEB-01"}),
            tool_call("read-js", "workspace_read", {"path": "website/script.js"}),
            tool_call("preview-js", "workspace_preview_write", {"path": "website/script.js", "content": JS, "requirement_id": "REQ-WEB-01"}),
            tool_call("write-js", "workspace_write", {"path": "website/script.js", "content": JS, "requirement_id": "REQ-WEB-01"}),
            {"content": "The biography interface is implemented across HTML, CSS, and JavaScript.\nOVERALL_STATUS: PASS"},
            tool_call("test", "run_command", {"command": "python -m pytest -q tests/e2e/test_biography_page.py"}),
            {"content": "The desktop/mobile Chromium test passed.\nOVERALL_STATUS: PASS"},
            {"content": "Review found no scoped implementation issue.\nOVERALL_STATUS: PASS"},
            {"content": "Final evidence is sufficient for the assigned website acceptance criteria.\nOVERALL_STATUS: PASS"},
        ]

    def chat(self, messages, tools=None, temperature=0.1):
        if not self.steps:
            raise AssertionError("PI²: X build provider exhausted its scripted calls")
        for message in reversed(messages):
            if message.get("role") == "tool":
                try:
                    result = json.loads(message.get("content", "{}"))
                except json.JSONDecodeError:
                    result = {}
                if isinstance(result, dict) and "returncode" in result:
                    response = self.steps.pop(0)
                    if int(result["returncode"]) == 0:
                        return response
                    return {"content": "The Chromium browser test failed.\nOVERALL_STATUS: FAIL"}
        return self.steps.pop(0)


@pytest.mark.skipif(
    importlib.util.find_spec("playwright") is None,
    reason="Install the optional browser extra to run Playwright E2E tests",
)
def test_pi2x_builds_biography_page(monkeypatch, tmp_path):
    monkeypatch.setenv("PI2X_WRITES_ENABLED", "true")
    monkeypatch.setenv("PI2X_WRITES_CONSENT", "I_ALLOW_WORKSPACE_WRITES")
    monkeypatch.setenv("PI2X_COMMANDS_ENABLED", "true")
    monkeypatch.setenv("PI2X_COMMANDS_CONSENT", "I_ALLOW_WORKSPACE_COMMANDS")
    monkeypatch.setenv("PI2X_PERMISSION_LEVEL", "extended-execution")

    shutil.copytree(ROOT / "website", tmp_path / "website")
    browser_test = tmp_path / "tests" / "e2e" / "test_biography_page.py"
    browser_test.parent.mkdir(parents=True)
    shutil.copy2(ROOT / "tests" / "e2e" / "test_biography_page.py", browser_test)

    workspace = Workspace(
      tmp_path,
        write_enabled=True,
        permission_level="extended-execution",
        allowed_commands=["python"],
        browser_enabled=True,
    )
    provider = BiographyProvider()
    engine = AgentEngine(
        provider,
        AgentRegistry(AGENTS),
        workspace,
        (AGENTS / "BOSS.md").read_text(encoding="utf-8"),
        max_parallel_agents=1,
        require_tests_for_code_changes=True,
    )

    result = asyncio.run(Orchestrator(engine).run(
        "Redesign the PI²: X website as a distinctive editorial biography page for the project.",
        parallel=1,
        session_id=f"pi2x-bio-build-{uuid.uuid4().hex[:12]}",
    ))

    assert result["status"] == "awaiting_verification", result
    assert result["completed"]["T-WEB-TEST"]["tool_evidence"][0]["passed"] is True
    assert not provider.steps
    assert (tmp_path / "website" / "index.html").read_text(encoding="utf-8") == HTML
    assert (tmp_path / "website" / "styles.css").read_text(encoding="utf-8") == CSS
    assert (tmp_path / "website" / "script.js").read_text(encoding="utf-8") == JS
