"""
Part C & F: Reproducible Learning Experiment Engine & Research Report Generator.

Supports Treatment vs Control experiments on the isolated synthetic_research cohort
(or benchmark EdNet metadata) with deterministic assignment, baseline/post/delayed/transfer
outcomes, Cohen's d effect size, 95% confidence intervals, and exportable reports.
"""
from __future__ import annotations

import csv
import io
import json
import math
import random
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ..models import InterventionRecord, LearningExperiment, QuestionAttempt, User


def _mean_sd(vals: list[float]) -> tuple[float, float]:
    if not vals:
        return 0.0, 0.0
    m = sum(vals) / len(vals)
    if len(vals) < 2:
        return m, 0.0
    var = sum((x - m) ** 2 for x in vals) / (len(vals) - 1)
    return m, math.sqrt(var)


def create_and_run_learning_experiment(
    db: Session,
    title: str,
    research_question: str,
    hypothesis: str,
    treatment_strategy: str = "prerequisite_reinforcement",
    control_strategy: str = "conventional_practice",
    cohort_scope: str = "synthetic_research",
    random_seed: int = 42,
) -> LearningExperiment:
    rng = random.Random(random_seed)
    syn_users = (
        db.query(User)
        .filter(User.cohort_type == "synthetic_research")
        .order_by(User.id.asc())
        .all()
    )
    if not syn_users:
        raise ValueError("Synthetic research cohort must be seeded before running cohort experiments.")

    shuffled = list(syn_users)
    rng.shuffle(shuffled)
    mid = len(shuffled) // 2
    treat_users = shuffled[:mid]
    ctrl_users = shuffled[mid:]

    def _collect_group_metrics(users_grp: list[User], is_treatment: bool) -> dict:
        uids = [u.id for u in users_grp]
        intvs = db.query(InterventionRecord).filter(InterventionRecord.user_id.in_(uids)).all()
        atts = db.query(QuestionAttempt).filter(QuestionAttempt.user_id.in_(uids)).all()
        baselines = [i.pre_mastery for i in intvs if i.pre_mastery is not None]
        posts = [i.post_mastery for i in intvs if i.post_mastery is not None]
        delayeds = [i.delayed_retention_score for i in intvs if i.delayed_retention_score is not None]
        transfers = [i.transfer_score for i in intvs if i.transfer_score is not None]
        gains = [i.learning_gain for i in intvs if i.learning_gain is not None]
        acc = (sum(1 for a in atts if a.is_correct) / len(atts)) if atts else 0.0
        m_gain, sd_gain = _mean_sd(gains)
        return {
            "n_learners": len(users_grp),
            "n_interventions": len(intvs),
            "baseline_mean": round(sum(baselines) / len(baselines), 4) if baselines else 0.0,
            "immediate_post_mean": round(sum(posts) / len(posts), 4) if posts else 0.0,
            "delayed_retention_mean": round(sum(delayeds) / len(delayeds), 4) if delayeds else 0.0,
            "transfer_mean": round(sum(transfers) / len(transfers), 4) if transfers else 0.0,
            "mean_gain": round(m_gain, 4),
            "sd_gain": round(sd_gain, 4),
            "attempt_accuracy": round(acc, 4),
            "raw_gains": gains,
            "role": "treatment" if is_treatment else "control",
        }

    t_res = _collect_group_metrics(treat_users, True)
    c_res = _collect_group_metrics(ctrl_users, False)

    # Compute Cohen's d and approximate 95% CI on mean difference
    g_t, g_c = t_res["raw_gains"], c_res["raw_gains"]
    diff = t_res["mean_gain"] - c_res["mean_gain"]
    n1, n2 = len(g_t), len(g_c)
    if n1 >= 2 and n2 >= 2:
        pooled_sd = math.sqrt(((n1 - 1) * (t_res["sd_gain"] ** 2) + (n2 - 1) * (c_res["sd_gain"] ** 2)) / max(1, n1 + n2 - 2))
        cohens_d = round(diff / pooled_sd, 4) if pooled_sd > 1e-6 else 0.0
        se_diff = math.sqrt((t_res["sd_gain"] ** 2) / n1 + (c_res["sd_gain"] ** 2) / n2)
        ci_low = round(diff - 1.96 * se_diff, 4)
        ci_high = round(diff + 1.96 * se_diff, 4)
    else:
        cohens_d, ci_low, ci_high = 0.0, 0.0, 0.0

    t_clean = {k: v for k, v in t_res.items() if k != "raw_gains"}
    c_clean = {k: v for k, v in c_res.items() if k != "raw_gains"}

    exp = LearningExperiment(
        title=title,
        research_question=research_question,
        hypothesis=hypothesis,
        cohort_scope=cohort_scope,
        treatment_strategy=treatment_strategy,
        control_strategy=control_strategy,
        random_seed=random_seed,
        sample_size_treatment=len(treat_users),
        sample_size_control=len(ctrl_users),
        baseline_json=json.dumps({"treatment": t_clean["baseline_mean"], "control": c_clean["baseline_mean"]}),
        outcomes_json=json.dumps({"treatment": t_clean, "control": c_clean, "mean_gain_diff": round(diff, 4)}),
        effect_size_cohens_d=cohens_d,
        ci_95_low=ci_low,
        ci_95_high=ci_high,
        study_design_label="synthetic_randomized_assignment",
        limitations=(
            "Executed on isolated synthetic_research personas (n=20). Does not constitute real-world "
            "empirical proof; results reflect deterministic synthetic assignment and persona trajectories."
        ),
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp


def serialize_learning_experiment(exp: LearningExperiment) -> dict:
    return {
        "id": exp.id,
        "title": exp.title,
        "research_question": exp.research_question,
        "hypothesis": exp.hypothesis,
        "cohort_scope": exp.cohort_scope,
        "treatment_strategy": exp.treatment_strategy,
        "control_strategy": exp.control_strategy,
        "random_seed": exp.random_seed,
        "sample_size_treatment": exp.sample_size_treatment,
        "sample_size_control": exp.sample_size_control,
        "baseline": json.loads(exp.baseline_json),
        "outcomes": json.loads(exp.outcomes_json),
        "effect_size_cohens_d": exp.effect_size_cohens_d,
        "ci_95_low": exp.ci_95_low,
        "ci_95_high": exp.ci_95_high,
        "study_design_label": exp.study_design_label,
        "limitations": exp.limitations,
        "created_at": exp.created_at.isoformat() if exp.created_at else None,
    }


def export_experiment_report(exp: LearningExperiment, fmt: str = "json") -> tuple[str, str]:
    """Part F: Export structured research report in JSON, CSV, or printable HTML."""
    data = serialize_learning_experiment(exp)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Field", "Value"])
        for k in ("id", "title", "research_question", "hypothesis", "cohort_scope", "treatment_strategy", "control_strategy", "random_seed", "sample_size_treatment", "sample_size_control", "effect_size_cohens_d", "ci_95_low", "ci_95_high", "study_design_label", "limitations", "created_at"):
            w.writerow([k, data.get(k)])
        w.writerow(["treatment_outcomes", json.dumps(data["outcomes"]["treatment"])])
        w.writerow(["control_outcomes", json.dumps(data["outcomes"]["control"])])
        return buf.getvalue(), "text/csv"

    if fmt == "html":
        t = data["outcomes"]["treatment"]
        c = data["outcomes"]["control"]
        html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>NEUROTRACE Research Report #{data['id']}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;color:#0f172a;line-height:1.5}}
h1,h2{{color:#1e293b}} table{{border-collapse:collapse;width:100%;margin:1rem 0}}
th,td{{border:1px solid #cbd5e1;padding:8px;text-align:left}} th{{background:#f1f5f9}}
.badge{{background:#ede9fe;color:#5b21b6;padding:2px 8px;border-radius:4px;font-size:12px}}</style></head>
<body><h1>NEUROTRACE X Research Report #{data['id']}: {data['title']}</h1>
<p><span class="badge">{data['study_design_label']}</span> · Cohort: <strong>{data['cohort_scope']}</strong> · Seed: {data['random_seed']}</p>
<h2>1. Research Question & Hypothesis</h2>
<p><strong>Question:</strong> {data['research_question']}</p>
<p><strong>Hypothesis:</strong> {data['hypothesis']}</p>
<h2>2. Group Outcomes</h2>
<table><tr><th>Group</th><th>Strategy</th><th>Learners</th><th>Baseline</th><th>Immediate Post</th><th>Delayed Retention</th><th>Transfer</th><th>Mean Gain</th></tr>
<tr><td>Treatment</td><td>{data['treatment_strategy']}</td><td>{t['n_learners']}</td><td>{t['baseline_mean']}</td><td>{t['immediate_post_mean']}</td><td>{t['delayed_retention_mean']}</td><td>{t['transfer_mean']}</td><td>{t['mean_gain']}</td></tr>
<tr><td>Control</td><td>{data['control_strategy']}</td><td>{c['n_learners']}</td><td>{c['baseline_mean']}</td><td>{c['immediate_post_mean']}</td><td>{c['delayed_retention_mean']}</td><td>{c['transfer_mean']}</td><td>{c['mean_gain']}</td></tr></table>
<h2>3. Statistical Summary & Limitations</h2>
<p>Cohen's d: <strong>{data['effect_size_cohens_d']}</strong> · 95% CI on mean gain difference: [{data['ci_95_low']}, {data['ci_95_high']}]</p>
<p><em>Limitations:</em> {data['limitations']}</p>
</body></html>"""
        return html, "text/html"

    return json.dumps(data, indent=2), "application/json"
