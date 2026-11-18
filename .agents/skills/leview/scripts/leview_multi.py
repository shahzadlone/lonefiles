#!/usr/bin/env python3
"""Build one safe navigation desk for several validated Leview packages.

The per-PR packages remain the source of truth.  This command only creates the
aggregate landing page, a deterministic manifest, and a copy of the hardened
Leview server rooted at ``lreview/`` so every package is reachable from one URL.
"""

from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any

import leview


SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
PR_SLUG_RE = re.compile(r"pr[0-9]+(?:-[a-z0-9][a-z0-9-]{0,63})?\Z")
VERDICT_LABELS = {
    "approve": "APPROVE",
    "comment": "COMMENT",
    "request-changes": "REQUEST CHANGES",
    "blocked": "BLOCKED",
}


class AggregateError(Exception):
    """A user-facing aggregate generation failure."""


def atomic_write(path: Path, payload: bytes, mode: int) -> None:
    """Replace one generated file without following an existing symlink."""
    if path.is_symlink():
        raise AggregateError(f"refusing symlink output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if temporary.exists() or temporary.is_symlink():
        raise AggregateError(f"temporary output already exists: {temporary}")
    try:
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            mode,
        )
        try:
            view = memoryview(payload)
            while view:
                written = os.write(descriptor, view)
                view = view[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.replace(temporary, path)
        os.chmod(path, mode)
    except BaseException:
        try:
            if temporary.is_file() and not temporary.is_symlink():
                temporary.unlink()
        except OSError:
            pass
        raise


def normalized_artifact(root: Path, value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = Path(os.path.abspath(os.path.normpath(os.fspath(candidate))))
    try:
        relative = candidate.relative_to(root)
    except ValueError as error:
        raise AggregateError(f"artifact is outside repository: {value}") from error
    if len(relative.parts) != 2 or relative.parts[0] != "lreview":
        raise AggregateError(f"artifact must be lreview/<slug>: {value}")
    slug = relative.parts[1]
    if SLUG_RE.fullmatch(slug) is None:
        raise AggregateError(f"artifact slug is not canonical: {slug}")
    if not PR_SLUG_RE.fullmatch(slug):
        raise AggregateError(f"aggregate artifacts must use PR slugs: {slug}")
    lreview = root / "lreview"
    if lreview.is_symlink() or not lreview.is_dir():
        raise AggregateError(f"lreview is not a real directory: {lreview}")
    if candidate.resolve(strict=True) != candidate or candidate.is_symlink() or not candidate.is_dir():
        raise AggregateError(f"artifact is not a real directory: {candidate}")
    return candidate


def read_package(path: Path, *, allow_drafts: bool = False) -> dict[str, Any]:
    review_path = path / "review.json"
    if review_path.is_symlink() or not review_path.is_file():
        raise AggregateError(f"missing review.json: {path}")
    try:
        data = json.loads(review_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise AggregateError(f"invalid review.json: {review_path}") from error
    if not isinstance(data, dict) or not isinstance(data.get("review"), dict):
        raise AggregateError(f"review.json has no review object: {review_path}")
    review = data["review"]
    required = ("slug", "title", "status", "verdict", "validated_issues", "target_url")
    if any(key not in review for key in required):
        raise AggregateError(f"review.json is missing aggregate fields: {review_path}")
    if review["status"] != "complete" and not (allow_drafts and review["status"] == "draft"):
        raise AggregateError(f"package is not complete; run leview validate first: {path}")
    try:
        leview.validate_generated(path)
    except leview.LeviewError as error:
        raise AggregateError(f"package validation failed: {path}: {error}") from error
    if review["slug"] != path.name:
        raise AggregateError(f"review slug does not match directory: {path}")
    if not isinstance(review["validated_issues"], int) or review["validated_issues"] < 0:
        raise AggregateError(f"validated_issues is invalid: {review_path}")
    findings = data.get("findings", [])
    if not isinstance(findings, list):
        raise AggregateError(f"findings is not a list: {review_path}")
    target_container = review.get("target", {})
    if not isinstance(target_container, dict) or not isinstance(target_container.get("github", {}), dict):
        raise AggregateError(f"review.json has no GitHub target metadata: {review_path}")
    target = target_container["github"]
    if not re.fullmatch(r"[0-9a-f]{40}", str(target.get("base_tip_sha", ""))) or not re.fullmatch(
        r"[0-9a-f]{40}", str(target.get("head_sha", ""))
    ):
        raise AggregateError(f"package is missing exact GitHub SHA pins: {review_path}")
    return {
        "slug": path.name,
        "title": str(review["title"]),
        "subtitle": str(review.get("subtitle", "")),
        "status": str(review["status"]),
        "has_replies": "author-replies.json" in review.get("artifact_manifest", []),
        "verdict": str(review["verdict"]),
        "summary": str(review.get("summary", "")),
        "validated_issues": review["validated_issues"],
        "comment_count": len(findings),
        "target_url": str(review["target_url"]),
        "repository": str(review.get("repository", "")),
        "base": str(target.get("base_tip_sha", "")),
        "head": str(target.get("head_sha", "")),
        "base_ref": str(review.get("base", "")),
        "head_ref": str(review.get("head", "")),
    }


def stack_order(packages: list[dict[str, Any]], preserve: bool) -> tuple[list[dict[str, Any]], bool]:
    """Topologically order exact base/head SHA links, preserving input ties."""
    if preserve or len(packages) < 2:
        return packages, False
    position = {item["slug"]: index for index, item in enumerate(packages)}
    edges = {item["slug"]: set() for item in packages}
    indegree = {item["slug"]: 0 for item in packages}
    by_base: dict[str, list[str]] = {}
    for item in packages:
        if item["base"]:
            by_base.setdefault(item["base"], []).append(item["slug"])
    for item in packages:
        for child in by_base.get(item["head"], []):
            if child == item["slug"] or child in edges[item["slug"]]:
                continue
            edges[item["slug"]].add(child)
            indegree[child] += 1
    ordered: list[dict[str, Any]] = []
    ready = [item["slug"] for item in packages if indegree[item["slug"]] == 0]
    ready.sort(key=position.__getitem__)
    while ready:
        slug = ready.pop(0)
        ordered.append(next(item for item in packages if item["slug"] == slug))
        for child in sorted(edges[slug], key=position.__getitem__):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
        ready.sort(key=position.__getitem__)
    edge_count = sum(len(children) for children in edges.values())
    if len(ordered) != len(packages):
        return packages, True
    # A linear stack has N-1 SHA links. Independent PRs and branches remain
    # deterministic but are explicitly marked as unresolved relationships.
    return ordered, edge_count < len(packages) - 1


def verdict_class(verdict: str) -> str:
    return {
        "approve": "approve",
        "comment": "comment",
        "request-changes": "request",
        "blocked": "blocked",
    }.get(verdict, "unknown")


def short(value: str) -> str:
    return value[:8] if len(value) >= 8 else value


def render_html(manifest: dict[str, Any]) -> str:
    encoded = json.dumps(manifest, ensure_ascii=True, separators=(",", ":"))
    cards: list[str] = []
    for index, item in enumerate(manifest["packages"], start=1):
        verdict = VERDICT_LABELS.get(item["verdict"], item["verdict"].upper())
        css = verdict_class(item["verdict"])
        replies = (
            f'<a class="open" href="{html.escape(item["slug"], quote=True)}/#author-replies">Conversations &amp; replies &nearr;</a>'
            if item.get("has_replies") else ""
        )
        status_label = "Draft" if item["status"] == "draft" else "Complete"
        cards.append(
            f'''<article class="package-card" data-verdict="{html.escape(item["verdict"])}" data-search="{html.escape((item["slug"] + " " + item["title"] + " " + item["summary"] + " " + item["base_ref"] + " " + item["head_ref"]).lower(), quote=True)}">
  <div class="card-top"><span class="sequence">{index:02d}</span><span class="stack-label">{status_label}</span><span class="verdict {css}">{html.escape(verdict)}</span></div>
  <h2><a href="{html.escape(item["slug"] + "/", quote=True)}">{html.escape(item["title"])}</a></h2>
  <p class="summary">{html.escape(item["summary"])}</p>
  <dl class="stats"><div><dt>Issues</dt><dd>{item["validated_issues"]}</dd></div><div><dt>Comments</dt><dd>{item["comment_count"]}</dd></div><div><dt>Base</dt><dd><code>{html.escape(short(item["base"]))}</code></dd></div><div><dt>Head</dt><dd><code>{html.escape(short(item["head"]))}</code></dd></div></dl>
  <p class="branches"><code>{html.escape(item["base_ref"])}</code> <span aria-hidden="true">-&gt;</span> <code>{html.escape(item["head_ref"])}</code></p>
  <div style="display:flex;flex-wrap:wrap;gap:1rem;margin-top:auto"><a class="open" href="{html.escape(item["slug"] + "/", quote=True)}">Open full review <span aria-hidden="true">-&gt;</span></a>{replies}</div>
</article>'''
        )
    package_count = len(manifest["packages"])
    comment_count = sum(item["comment_count"] for item in manifest["packages"])
    issue_count = sum(item["validated_issues"] for item in manifest["packages"])
    relationship_note = (
        "SHA-linked stack order inferred from exact base/head pins."
        if not manifest.get("stack_unresolved")
        else "Some targets are not one linear SHA-linked stack; displayed order is deterministic input order."
    )
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark"><link rel="icon" href="data:,"><title>{html.escape(manifest["title"])} - Leview</title>
<style>
:root {{ color-scheme: light; --canvas:#e8eae3; --paper:#f6f5ef; --ink:#292a27; --muted:#68706b; --line:#cbd0c8; --red:#c4122c; --teal:#1d665d; --shadow:0 18px 48px rgba(41,42,39,.08); }}
@media (prefers-color-scheme:dark) {{ :root {{ color-scheme:dark; --canvas:#191a18; --paper:#222320; --ink:#f0efe8; --muted:#b1b8b1; --line:#40453f; --red:#ff6d80; --teal:#79cbbb; --shadow:0 18px 48px rgba(0,0,0,.3); }} }}
:root[data-theme="dark"] {{ color-scheme:dark; --canvas:#191a18; --paper:#222320; --ink:#f0efe8; --muted:#b1b8b1; --line:#40453f; --red:#ff6d80; --teal:#79cbbb; --shadow:0 18px 48px rgba(0,0,0,.3); }} :root[data-theme="light"] {{ color-scheme:light; --canvas:#e8eae3; --paper:#f6f5ef; --ink:#292a27; --muted:#68706b; --line:#cbd0c8; --red:#c4122c; --teal:#1d665d; --shadow:0 18px 48px rgba(41,42,39,.08); }}
* {{ box-sizing:border-box; }} body {{ margin:0; background:var(--canvas); color:var(--ink); font:15px/1.55 Avenir Next,Gill Sans,Trebuchet MS,sans-serif; }} a {{ color:inherit; }} .skip {{ position:absolute; left:-9999px; top:12px; padding:9px 12px; background:var(--paper); color:var(--ink); z-index:5; }} .skip:focus {{ left:12px; }}
.masthead {{ position:sticky; top:0; z-index:4; display:flex; align-items:center; justify-content:space-between; gap:16px; padding:16px clamp(18px,4vw,54px); border-bottom:1px solid var(--line); background:color-mix(in srgb,var(--canvas) 92%,transparent); backdrop-filter:blur(12px); }} .wordmark {{ font:700 13px/1 Charter,Palatino,serif; letter-spacing:.08em; text-transform:uppercase; }} .mark {{ display:inline-grid; place-items:center; width:30px; height:30px; margin-right:9px; border:1px solid var(--red); color:var(--red); }} .mast-actions {{ display:flex; gap:9px; align-items:center; }} button,input {{ font:inherit; }} button {{ cursor:pointer; }} .theme {{ border:1px solid var(--line); background:var(--paper); color:var(--ink); padding:8px 11px; }}
.shell {{ max-width:1180px; margin:0 auto; padding:clamp(32px,7vw,86px) clamp(18px,4vw,54px) 80px; }} .eyebrow {{ margin:0 0 14px; color:var(--red); font:700 12px/1.2 Avenir Next,Gill Sans,sans-serif; letter-spacing:.16em; text-transform:uppercase; }} h1,h2 {{ font-family:Charter,Iowan Old Style,Palatino,serif; font-weight:700; }} h1 {{ max-width:850px; margin:0; font-size:clamp(38px,7vw,82px); line-height:.97; letter-spacing:-.045em; }} .lede {{ max-width:760px; margin:24px 0 0; color:var(--muted); font-size:18px; }} .overview {{ display:flex; flex-wrap:wrap; gap:10px; margin:28px 0 38px; }} .metric {{ min-width:125px; padding:14px 16px; background:var(--paper); border:1px solid var(--line); box-shadow:var(--shadow); }} .metric strong {{ display:block; font:700 27px/1 Charter,Palatino,serif; }} .metric span {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.1em; }}
.stackline {{ margin:0 0 25px; padding:13px 15px; overflow:auto; background:var(--paper); border-left:3px solid var(--teal); color:var(--muted); white-space:nowrap; }} .stackline a {{ color:var(--teal); font-weight:700; }} .relationship-note {{ display:block; margin-top:7px; color:var(--muted); font-size:12px; white-space:normal; }} .controls {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:22px 0; }} .search {{ flex:1 1 280px; min-height:42px; padding:10px 13px; border:1px solid var(--line); background:var(--paper); color:var(--ink); }} .filter {{ min-height:42px; padding:9px 12px; border:1px solid var(--line); background:var(--paper); color:var(--ink); }} .count {{ margin-left:auto; color:var(--muted); font-size:13px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr)); gap:17px; }} .package-card {{ position:relative; display:flex; flex-direction:column; min-height:290px; padding:22px; background:var(--paper); border:1px solid var(--line); box-shadow:var(--shadow); }} .package-card[hidden] {{ display:none; }} .card-top {{ display:flex; align-items:center; gap:9px; color:var(--muted); font-size:11px; letter-spacing:.1em; }} .sequence {{ color:var(--red); font:700 24px/1 Charter,Palatino,serif; letter-spacing:0; }} .stack-label {{ flex:1; }} .verdict {{ padding:5px 7px; border:1px solid currentColor; font-weight:700; letter-spacing:.04em; }} .approve {{ color:var(--teal); }} .comment {{ color:#9a6b00; }} .request,.blocked {{ color:var(--red); }} .package-card h2 {{ margin:24px 0 10px; font-size:29px; line-height:1.03; }} .package-card h2 a {{ text-decoration:none; }} .package-card h2 a:hover {{ text-decoration:underline; text-decoration-thickness:2px; text-underline-offset:4px; }} .summary {{ margin:0; color:var(--muted); }} .stats {{ display:grid; grid-template-columns:repeat(4,1fr); gap:7px; margin:22px 0 11px; }} .stats div {{ min-width:0; padding-top:8px; border-top:1px solid var(--line); }} dt {{ color:var(--muted); font-size:10px; text-transform:uppercase; letter-spacing:.08em; }} dd {{ margin:3px 0 0; font:700 17px/1 Charter,Palatino,serif; }} code {{ font:12px/1.45 Berkeley Mono,Cascadia Code,SFMono,Consolas,monospace; overflow-wrap:anywhere; }} .branches {{ margin:0 0 17px; color:var(--muted); font-size:12px; overflow-wrap:anywhere; }} .open {{ margin-top:auto; color:var(--teal); font-weight:700; text-decoration:none; }} .open:hover {{ text-decoration:underline; text-underline-offset:4px; }} .empty {{ padding:30px; background:var(--paper); border:1px solid var(--line); color:var(--muted); }} footer {{ margin-top:40px; color:var(--muted); font-size:13px; }}
@media (max-width:650px) {{ .masthead {{ align-items:flex-start; }} .mast-actions {{ flex-wrap:wrap; justify-content:flex-end; }} .stats {{ grid-template-columns:repeat(2,1fr); }} .count {{ width:100%; margin-left:0; }} }} @media (prefers-reduced-motion:reduce) {{ *,*:before,*:after {{ scroll-behavior:auto!important; transition:none!important; }} }}
.sr-only {{ position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0; }}
</style>
</head>
<body>
<a class="skip" href="#packages">Skip to PR reviews</a>
<header class="masthead"><div class="wordmark"><span class="mark">L/R</span>Leview / review desk</div><div class="mast-actions"><a href="aggregate.json">Manifest</a><button class="theme" id="theme" type="button">Theme</button></div></header>
<main class="shell" id="report"><p class="eyebrow">Multi-PR review desk</p><h1>{html.escape(manifest["title"])}</h1><p class="lede">{html.escape(manifest["description"])}</p>
<section class="overview" aria-label="Review totals"><div class="metric"><strong>{package_count}</strong><span>PRs</span></div><div class="metric"><strong>{issue_count}</strong><span>validated issues</span></div><div class="metric"><strong>{comment_count}</strong><span>copy-ready comments</span></div><div class="metric"><strong>{len([p for p in manifest["packages"] if p["verdict"] == "approve"])}</strong><span>clean verdicts</span></div></section>
<p class="stackline" aria-label="Stack order">{''.join((f'<a href="{html.escape(p["slug"] + "/", quote=True)}">{html.escape(p["slug"])}</a>' + (' <span aria-hidden="true">-&gt;</span> ' if i < package_count - 1 else '')) for i,p in enumerate(manifest["packages"]))}<span class="relationship-note">{html.escape(relationship_note)}</span></p>
<section class="controls" aria-label="PR filters"><label class="sr-only" for="search">Search reviews</label><input class="search" id="search" type="search" placeholder="Search PR, branch, finding, or behavior" autocomplete="off"><label class="sr-only" for="verdict">Filter verdict</label><select class="filter" id="verdict"><option value="">All verdicts</option><option value="approve">Approve</option><option value="comment">Comment</option><option value="request-changes">Request changes</option><option value="blocked">Blocked</option></select><span class="count" id="count" role="status" aria-live="polite">{package_count} PRs shown</span></section>
<section class="grid" id="packages" aria-label="PR review packages">{''.join(cards)}</section><section class="empty" id="empty" hidden><strong>No matching PRs.</strong> Clear the search or verdict filter.</section>
<footer>Each package passes artifact validation before appearing here. Draft packages retain their stated verification limits; see each PR for evidence, discussion capture time, and review status.</footer></main>
<script>
const cards=[...document.querySelectorAll('.package-card')], search=document.querySelector('#search'), verdict=document.querySelector('#verdict'), count=document.querySelector('#count'), empty=document.querySelector('#empty');
function apply() {{ const q=search.value.trim().toLowerCase(), v=verdict.value; let shown=0; cards.forEach(card=>{{ const ok=(!q||card.dataset.search.includes(q))&&(!v||card.dataset.verdict===v); card.hidden=!ok; if(ok) shown++; }}); count.textContent=`${{shown}} PR${{shown===1?'':'s'}} shown`; empty.hidden=shown!==0; }}
search.addEventListener('input',apply); verdict.addEventListener('change',apply); document.addEventListener('keydown',event=>{{ if(event.key==='/'&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)){{event.preventDefault();search.focus();}} }});
const theme=document.querySelector('#theme');
function setTheme(value) {{ document.documentElement.dataset.theme=value; theme.textContent=value==='dark'?'Light theme':'Dark theme'; }}
try {{ const saved=localStorage.getItem('leview-aggregate-theme'); if(saved==='dark'||saved==='light') setTheme(saved); }} catch (_error) {{}}
theme.addEventListener('click',()=>{{ const dark=document.documentElement.dataset.theme!=='dark'; const value=dark?'dark':'light'; setTheme(value); try {{ localStorage.setItem('leview-aggregate-theme',value); }} catch (_error) {{}} }});
</script>
</body></html>'''


def build(root: Path, artifacts: list[str], title: str, description: str, preserve: bool, *, allow_drafts: bool = False) -> Path:
    root = Path(os.path.abspath(os.path.normpath(os.fspath(root))))
    if root.is_symlink() or not root.is_dir():
        raise AggregateError(f"root is not a real directory: {root}")
    packages = [read_package(normalized_artifact(root, value), allow_drafts=allow_drafts) for value in artifacts]
    slugs = [item["slug"] for item in packages]
    if len(set(slugs)) != len(slugs):
        raise AggregateError("duplicate PR artifact")
    packages, cycle = stack_order(packages, preserve)
    repository = packages[0]["repository"] if packages else ""
    manifest = {
        "schema_version": 1,
        "title": title,
        "description": description,
        "repository": repository,
        "stack_order": [item["slug"] for item in packages],
        "stack_unresolved": cycle,
        "packages": packages,
    }
    lreview = root / "lreview"
    if lreview.is_symlink() or not lreview.is_dir():
        raise AggregateError(f"missing real lreview directory: {lreview}")
    atomic_write(lreview / "aggregate.json", (json.dumps(manifest, indent=2, ensure_ascii=True) + "\n").encode("ascii"), 0o644)
    atomic_write(lreview / "index.html", render_html(manifest).encode("ascii"), 0o644)
    skill_root = Path(__file__).resolve().parent.parent
    server = skill_root / "assets" / "server.py"
    if server.is_symlink() or not server.is_file():
        raise AggregateError(f"missing hardened server asset: {server}")
    atomic_write(lreview / "server.py", server.read_bytes(), 0o755)
    for name in ("BSL.txt", "APL.txt"):
        license_path = skill_root / "licenses" / name
        if license_path.is_symlink() or not license_path.is_file():
            raise AggregateError(f"missing license asset: {license_path}")
        atomic_write(lreview / name, license_path.read_bytes(), 0o644)
    return lreview / "index.html"


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build one aggregate viewer for validated Leview PR packages.")
    parser.add_argument("--root", default=".", help="repository root")
    parser.add_argument("--artifact", action="append", required=True, help="lreview/<pr-slug>, repeat once per PR")
    parser.add_argument("--title", default="Stacked PR review", help="aggregate page title")
    parser.add_argument("--description", default="A single navigable desk for independently validated pull-request reviews.", help="aggregate page description")
    parser.add_argument("--preserve-input-order", action="store_true", help="do not topologically order matching base/head SHAs")
    parser.add_argument("--allow-drafts", action="store_true", help="include validated drafts with visible draft status and limitations")
    return parser


def main() -> int:
    try:
        args = parser().parse_args()
        output = build(Path(args.root), args.artifact, args.title, args.description, args.preserve_input_order, allow_drafts=args.allow_drafts)
        print(f"Built aggregate viewer: {output}")
        print(f"Serve aggregate viewer: python3 {output.parent / 'server.py'}")
        return 0
    except (AggregateError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
