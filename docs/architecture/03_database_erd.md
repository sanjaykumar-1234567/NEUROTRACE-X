# 3. Database Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ learning_sessions : owns
    users ||--o{ question_attempts : submits
    users ||--o{ learner_concept_mastery : tracks
    users ||--o{ mastery_snapshots : records
    users ||--o{ cognitive_evidence : generates
    users ||--o{ misconception_hypotheses : has
    users ||--o{ intervention_records : receives
    users ||--o{ tutor_interactions : engages
    courses ||--o{ concepts : contains
    concepts ||--o{ concept_prerequisites : requires
    concepts ||--o{ questions : tests
    concepts ||--o{ cognitive_evidence : evidences
    concepts ||--o{ learner_concept_mastery : measures
    learning_sessions ||--o{ question_attempts : groups
    questions ||--o{ question_attempts : answered_in
    model_versions ||--o{ model_experiments : evaluates
```
