"""Dependency-ordered sub-question DAG constructor and topological wave scheduler."""
from __future__ import annotations

import re
from collections import deque
from typing import Any

from . import FacetTask

_FACET_CATALOG: list[tuple[str, re.Pattern[str], list[str], str]] = [
    (
        "scope_and_system",
        re.compile(r"\b(?:catalyst|material|patient|cohort|population|anode|cathode|enzyme|polymer|substrate|reactor|cell|system|architecture)\b|对象|体系|材料|人群", re.I),
        [],
        "Stop once target system/cohort boundaries and baseline definitions are anchored from local sources.",
    ),
    (
        "mechanism_and_pathway",
        re.compile(r"\b(?:mechanism|pathway|kinetics|active\s+site|selectivity|interface|transport|regulation|binding|adsorption|fibrillation|degradation)\b|机制|机理|路径", re.I),
        ["scope_and_system"],
        "Stop when primary mechanistic hypotheses and mediating variables are extracted with verbatim quotes.",
    ),
    (
        "methods_and_comparators",
        re.compile(r"\b(?:method|protocol|comparator|baseline|control|versus|vs\.?|benchmark|pressure|temperature|synthesis|doped|coating|interlayer)\b|方法|对照|基线|工艺", re.I),
        ["scope_and_system"],
        "Stop when all distinct interventions, operating conditions, and control arms in the local batch are catalogued.",
    ),
    (
        "outcomes_and_conflicts",
        re.compile(r"\b(?:efficiency|yield|stability|conductivity|accuracy|retention|survival|outcome|conflict|discrepancy|benefit|no\s+significant)\b|效果|结局|性能|冲突", re.I),
        ["mechanism_and_pathway", "methods_and_comparators"],
        "Stop when quantitative/directional outcomes and opposing-direction pairs are reconciled without partisan selection.",
    ),
    (
        "boundaries_and_gaps",
        re.compile(r"\b(?:gap|limitation|unclear|unsolved|future\s+work|scalability|constraint|boundary|retracted|missing)\b|空白|局限|边界|约束", re.I),
        ["outcomes_and_conflicts"],
        "Stop when batch-internal gaps and explicit open questions are separated from external global-completeness claims.",
    ),
]

_STOP_TOKENS = {
    "about", "across", "after", "against", "among", "analysis", "based", "between", "could",
    "does", "during", "effect", "effects", "evidence", "from", "have", "into", "literature",
    "local", "more", "most", "only", "over", "paper", "papers", "question", "research",
    "results", "review", "should", "sources", "study", "studies", "than", "that", "their",
    "these", "this", "through", "under", "using", "what", "when", "where", "which", "with",
}


class FacetDagPlanner:
    """Decomposes a research question into a dependency-ordered sub-question DAG."""

    def build(self, case_data: dict[str, Any], task_text: str) -> tuple[list[FacetTask], dict[str, Any]]:
        question = str(
            case_data.get("research_question")
            or case_data.get("question")
            or case_data.get("topic")
            or case_data.get("task_instruction")
            or ""
        ).strip()
        combined_prompt = f"{question}\n{task_text}".strip()
        core_terms = self._extract_salient_terms(combined_prompt)

        # Honor explicit sub_questions if supplied by the case descriptor
        explicit = case_data.get("sub_questions") or case_data.get("subquestions")
        if isinstance(explicit, list) and explicit:
            tasks = self._from_explicit(explicit, core_terms)
        else:
            tasks = self._from_facets(question, combined_prompt, core_terms)

        waves = self._topological_waves(tasks)
        plan = {
            "network_used": False,
            "planner_mode": "kahn_topological_waves",
            "execution_stages": waves,
            "global_stop_policy": "Halt once every DAG node has been aligned against all non-retracted local sources without external network retrieval.",
        }
        return tasks, plan

    @staticmethod
    def _extract_salient_terms(text: str) -> list[str]:
        found = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}|[\u4e00-\u9fff]{2,5}", text.lower())
        seen: list[str] = []
        for tok in found:
            if tok in _STOP_TOKENS or tok.isdigit():
                continue
            if tok not in seen:
                seen.append(tok)
            if len(seen) >= 14:
                break
        return seen

    def _from_explicit(self, raw_list: list[Any], core_terms: list[str]) -> list[FacetTask]:
        tasks: list[FacetTask] = []
        for idx, item in enumerate(raw_list, 1):
            if isinstance(item, str):
                sq_id = f"SQ{idx}"
                kws = self._extract_salient_terms(item) or core_terms[:5]
                tasks.append(FacetTask(sq_id, f"custom_{idx}", item, [f"SQ{idx-1}"] if idx > 1 else [], kws[:8], "Stop after aligning all local records to this sub-question."))
            elif isinstance(item, dict):
                sq_id = str(item.get("sq_id") or item.get("id") or f"SQ{idx}")
                desc = str(item.get("question") or item.get("description") or item.get("prompt") or f"Sub-question {idx}")
                deps = [str(d) for d in (item.get("depends_on") or []) if str(d).strip()]
                kws = [str(k).lower() for k in (item.get("query_terms") or item.get("keywords") or []) if str(k).strip()]
                if not kws:
                    kws = self._extract_salient_terms(desc) or core_terms[:5]
                stop = str(item.get("stop_condition") or "Stop once local corpus evidence and caveats for this sub-question are exhausted.")
                tasks.append(FacetTask(sq_id, str(item.get("facet") or f"facet_{idx}"), desc, deps, kws[:8], stop))
        return tasks

    def _from_facets(self, question: str, combined_prompt: str, core_terms: list[str]) -> list[FacetTask]:
        active: list[tuple[str, list[str], str]] = []
        for facet_name, pattern, raw_deps, stop_rule in _FACET_CATALOG:
            if pattern.search(combined_prompt):
                active.append((facet_name, raw_deps, stop_rule))
        if len(active) < 3:
            active = [(f, d, s) for f, _, d, s in _FACET_CATALOG[:4]]

        facet_to_id: dict[str, str] = {}
        for idx, (fname, _, _) in enumerate(active, 1):
            facet_to_id[fname] = f"SQ{idx}"

        q_short = question[:140] if question else "the supplied research problem"
        tasks: list[FacetTask] = []
        for idx, (fname, raw_deps, stop_rule) in enumerate(active, 1):
            sq_id = facet_to_id[fname]
            deps = [facet_to_id[d] for d in raw_deps if d in facet_to_id and facet_to_id[d] != sq_id]
            facet_words = [w for w in fname.split("_") if w not in {"and", "the"}]
            kws = list(dict.fromkeys(core_terms[:6] + facet_words))[:8]
            prompt = f"Assess {fname.replace('_', ' ')} for {q_short}"
            tasks.append(FacetTask(sq_id, fname, prompt, deps, kws, stop_rule))
        return tasks

    @staticmethod
    def _topological_waves(tasks: list[FacetTask]) -> list[dict[str, Any]]:
        valid_ids = {t.sq_id for t in tasks}
        indeg: dict[str, int] = {t.sq_id: 0 for t in tasks}
        children: dict[str, list[str]] = {t.sq_id: [] for t in tasks}
        for t in tasks:
            for dep in t.depends_on:
                if dep in valid_ids and dep != t.sq_id:
                    indeg[t.sq_id] += 1
                    children[dep].append(t.sq_id)

        ready = deque(sorted(nid for nid, d in indeg.items() if d == 0))
        waves: list[dict[str, Any]] = []
        visited: set[str] = set()
        stage_idx = 0
        while ready:
            layer = sorted(ready)
            ready.clear()
            waves.append({"stage": stage_idx, "parallel_subquestions": layer})
            stage_idx += 1
            for nid in layer:
                visited.add(nid)
                for ch in children[nid]:
                    indeg[ch] -= 1
                    if indeg[ch] == 0:
                        ready.append(ch)
        leftover = sorted(valid_ids - visited)
        if leftover:
            waves.append({"stage": stage_idx, "parallel_subquestions": leftover})
        return waves
