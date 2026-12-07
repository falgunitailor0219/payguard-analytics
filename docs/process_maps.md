# Process maps

## As-is: month-end fraud reporting (before PayGuard)

```mermaid
flowchart LR
    A[Export auth log<br/>from core system] --> B[Excel VLOOKUP<br/>to chargeback export]
    B --> C[Manual pivot by channel]
    C --> D[Email to Head of Fraud]
    D --> E{Late chargebacks<br/>arrive?}
    E -- yes --> A
    E -- no --> F[Monthly pack]
```

Pain: 6-week lag, repeated restatements, no data-quality checks.

## To-be: daily automated pipeline

```mermaid
flowchart LR
    subgraph Sources
        S1[Authorization log]
        S2[Chargebacks & fraud cases]
        S3[Processor settlement files]
        S4[GL postings]
    end
    Sources --> L[Load raw<br/>typed COPY]
    L --> SP[PySpark merchant<br/>risk signals]
    L --> ST[dbt staging<br/>+ tests]
    ST --> INT[dbt intermediate<br/>features & recon]
    INT --> M[dbt marts<br/>star schema]
    M --> Q{All tests pass?}
    Q -- no --> X[Stop & alert<br/>data engineering]
    Q -- yes --> ML[Fraud model<br/>scoring]
    Q -- yes --> EXP[Experiment<br/>readout]
    M --> D[Streamlit / Power BI]
    SP --> D
    ML --> D
    EXP --> D
```

## Settlement exception triage (to-be)

```mermaid
flowchart TD
    A[Daily recon run] --> B{Recon status}
    B -- matched / in_transit --> Z[No action]
    B -- exception --> C{Priority}
    C -- P1 --> D[Same-day: analyst assigned]
    C -- P2 --> E[Within 2 business days]
    C -- P3 late settlement --> F[Log against acquirer SLA scorecard]
    D --> G{Exception type}
    E --> G
    G -- missing_in_processor --> H[Raise inquiry with acquirer]
    G -- duplicate_settlement --> I[Request reversal]
    G -- amount_mismatch --> J[Check partial capture / FX<br/>then adjust]
    G -- missing_in_ledger --> K[Manual GL entry<br/>finance approval]
    H & I & J & K --> L[Resolved in next recon?]
    L -- no, > 7 days --> M[Escalate to payments ops lead]
    L -- yes --> Z
```

## Fraud rule change lifecycle

```mermaid
flowchart LR
    A[Hypothesis from<br/>typology trend] --> B[Define primary metric<br/>+ guardrail + sample size]
    B --> C[50/50 card-level<br/>randomisation]
    C --> D[Wait for label<br/>maturity]
    D --> E[Readout: SRM check,<br/>bootstrap CIs]
    E --> F{Decision}
    F -- ship --> G[Roll out to 100%]
    F -- extend --> D
    F -- iterate --> A
```
