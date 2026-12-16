# 6. Adaptive Learning & Intervention Loop

```mermaid
flowchart TD
    Obs["Observed Mastery + Retention R(t) + Prerequisite Exposure"] --> Rank["Adaptive Revision Scorer"]
    Rank --> Plan["Prioritized Study Plan & Adaptive Mission Steps"]
    Plan --> Studio["Learner Executes Targeted Studio / Tutor Activity"]
    Studio --> Intv["InterventionRecord Created (triggering diagnosis + concept)"]
    Intv --> Imm["Immediate Post-Intervention Assessment"]
    Imm --> Delay["Delayed Retention Retest (hours/days later)"]
    Delay --> Trans["Independent Near/Far Transfer Task"]
    Trans --> Eff["Intervention Effectiveness Observatory (Immediate vs Delayed vs Transfer)"]
    Eff --> Reassess["Digital Twin Reassessment"]
```
