"""LangGraph orchestration of the clawbot.

    bootstrap -> discover -> fetch -> verify -> (retry?) -> api -> extract -> report

`fetch` runs the concurrent direct pass, then escalates blocked/WAF targets to
the browser. `verify` checks every artifact and feeds a bounded re-fetch loop.
The live browser session and config travel in a non-serialized Resources object
(LangGraph state stays plain data, so it remains checkpoint/resume friendly).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import api_harvest, discovery, extract, fetch, verify
from .config import Config
from .manifest import Manifest
from .session import BrowserSession
from .targets import Target

log = logging.getLogger("iiag.graph")


@dataclass
class Resources:
    cfg: Config
    session: BrowserSession
    manifest: Manifest
    targets: list[Target] = field(default_factory=list)  # by url


def _keep_last(_a, b):
    return b


class State(TypedDict, total=False):
    target_urls: Annotated[list[str], _keep_last]
    escalate: Annotated[list[str], _keep_last]
    failed_verify: Annotated[list[str], _keep_last]
    retries: Annotated[int, _keep_last]
    api_results: Annotated[list[dict], _keep_last]
    extracted: Annotated[list[str], _keep_last]
    normalized: Annotated[str | None, _keep_last]
    summary: Annotated[dict, _keep_last]


def build_graph(res: Resources):
    by_url: dict[str, Target] = {}

    def bootstrap(state: State) -> State:
        res.cfg.ensure_dirs()
        log.info("bootstrap: out=%s", res.cfg.out_dir)
        return {"retries": 0}

    def discover(state: State) -> State:
        targets = discovery.discover_files(res.session, res.cfg) if res.cfg.harvest_files else []
        res.targets = targets
        by_url.clear()
        by_url.update({t.url: t for t in targets})
        return {"target_urls": [t.url for t in targets]}

    def do_fetch(state: State) -> State:
        targets = [by_url[u] for u in state.get("target_urls", [])]
        direct = [t for t in targets if t.strategy == "direct"]
        browser = [t for t in targets if t.strategy == "browser"]
        # 1) concurrent direct pass
        dres = fetch.fetch_direct(direct, res.cfg, res.manifest)
        fetch.commit([r for r in dres if r["status"] == "ok"], res.manifest)
        escalate = [r["url"] for r in dres if r["status"] == "escalate"]
        # 2) browser pass: WAF-gated + escalated
        bres = fetch.fetch_browser(
            browser + [by_url[u] for u in escalate], res.cfg, res.manifest, res.session)
        fetch.commit(bres, res.manifest)
        still = [r["url"] for r in bres if r["status"] != "ok"]
        return {"escalate": still}

    def do_verify(state: State) -> State:
        targets = [by_url[u] for u in state.get("target_urls", [])]
        bad: list[str] = []
        for t in targets:
            dest = t.dest(res.cfg.raw_dir)
            ok, why = verify.verify_file(dest)
            res.manifest.update(t.url, verified=bool(ok), verify_note=why)
            if not ok:
                bad.append(t.url)
        res.manifest.save()
        return {"failed_verify": bad}

    def reverify_route(state: State) -> str:
        bad = state.get("failed_verify", [])
        if bad and state.get("retries", 0) < res.cfg.max_verify_retries:
            return "refetch"
        return "api"

    def refetch(state: State) -> State:
        bad = state.get("failed_verify", [])
        log.info("re-fetch %d unverified via browser (retry %d)",
                 len(bad), state.get("retries", 0) + 1)
        targets = [by_url[u] for u in bad]
        # unverified targets have verified=False in the manifest, so the browser
        # path will re-pull them rather than skip.
        bres = fetch.fetch_browser(targets, res.cfg, res.manifest, res.session)
        fetch.commit(bres, res.manifest)
        return {"retries": state.get("retries", 0) + 1}

    def do_api(state: State) -> State:
        if not res.cfg.harvest_api:
            return {"api_results": []}
        return {"api_results": api_harvest.harvest_api(res.session, res.cfg, res.manifest)}

    def do_extract(state: State) -> State:
        members = extract.unpack_dataset(res.cfg)
        norm = extract.normalize_long(res.cfg)
        return {"extracted": members, "normalized": norm}

    def report(state: State) -> State:
        summary = res.manifest.summary()
        summary["normalized"] = state.get("normalized")
        summary["unverified"] = state.get("failed_verify", [])
        log.info("DONE: %s", summary)
        return {"summary": summary}

    g = StateGraph(State)
    g.add_node("bootstrap", bootstrap)
    g.add_node("discover", discover)
    g.add_node("fetch", do_fetch)
    g.add_node("verify", do_verify)
    g.add_node("refetch", refetch)
    g.add_node("api", do_api)
    g.add_node("extract", do_extract)
    g.add_node("report", report)

    g.add_edge(START, "bootstrap")
    g.add_edge("bootstrap", "discover")
    g.add_edge("discover", "fetch")
    g.add_edge("fetch", "verify")
    g.add_conditional_edges("verify", reverify_route, {"refetch": "refetch", "api": "api"})
    g.add_edge("refetch", "verify")
    g.add_edge("api", "extract")
    g.add_edge("extract", "report")
    g.add_edge("report", END)
    return g.compile()
