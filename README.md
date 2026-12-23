# IntelliCredit

Seven agents read a corporate loan application, check its documents against each other, score it and write the credit memo. Every figure points back to the input fields it came from.

Built for a hackathon at IIT Hyderabad, March 2026.

![Live appraisal](docs/live-appraisal.png)

## What it does

- **Reconciles GST returns.** Compares the tax credit a borrower claimed (GSTR-3B) with what its suppliers reported (GSTR-2A), and declared sales with invoices (GSTR-1).
- **Reads bank conduct.** Finds bounced payments, edited running balances, and money that leaves and returns to the same party within a week.
- **Explains the score.** Shows the Five Cs, their weights and the evidence behind each figure.
- **Finds what would change the answer.** Searches for the smallest change in loan size, tenor, collateral or equity that improves the outcome. Each suggestion is confirmed by re-running the whole pipeline.
- **Writes the memo.** Produces a Word document.

## The pipeline

```mermaid
flowchart LR
    D[Documents] --> F[Financials] & G[GST] & B[Bank] & S[Site visit]
    F & G & B & S --> R[Risk]
    R --> C[Decision]
    C -.-> X[Counterfactual search]
    X -.->|re-runs the pipeline| D
```

The graph runs on LangGraph, with the four middle agents side by side.

The agents are rules and arithmetic, not language models, so the same file always gets the same answer. A trained default model would need loan outcomes, which this project doesn't have, so the score is a policy scorecard.

| Score | Outcome |
|---|---|
| 75 or more | Approve |
| 50 to 75 | Conditional |
| Below 50 | Reject |

Some findings override the score. Suspected tax-credit fraud, circular trading, an edited bank statement, negative net worth, a wilful defaulter or a DSCR below 1 always reject. Any high-severity finding makes an approval conditional.

## Sample results

All three companies are fictional and written for this project.

| Sample | Score | Outcome | Why |
|---|---|---|---|
| Kaveri Weaves | 88.4 | Approve | DSCR 1.56, spread-out buyers |
| Hosahalli Agro Foods | 62.6 | Conditional | One buyer is 46% of sales. Cutting the loan from ₹900 to ₹619 lakh would get it approved. |
| Northgate Exim | 0.9 | Reject | Tax credit 38% above suppliers' filings, and 27% of receipts are circular |

## Run it

You need Python 3.10+ and Node 22.12+.

```bash
cd backend
pip install -e ".[dev]"
uvicorn intellicredit.api:app
```

In a second terminal:

```bash
npm install
npm run dev
```

Open <http://localhost:8080/live>. Run a sample, or upload an application as JSON in the format of `backend/samples/`.

Tests: `pytest` in `backend/`, and `npm test` in the root.

## API

| Endpoint | Purpose |
|---|---|
| `POST /appraise` | All agent reports and counterfactuals |
| `POST /appraise/stream` | The same, one JSON line per agent as it finishes |
| `POST /memo` | Word memo |
| `GET /samples`, `GET /samples/{id}` | Sample applications |

FastAPI serves interactive docs at `/docs`.

## Limits

- **Only the Live Appraisal page uses the backend.** The other screens are an interface demo with prepared data, and say so.
- Input is structured JSON. There is no PDF reading and no live connection to Account Aggregator, GSTN or credit bureaus.
- The thresholds and weights are reasonable defaults, not calibrated on real loans.
- It is a prototype. A credit officer must review every recommendation.
