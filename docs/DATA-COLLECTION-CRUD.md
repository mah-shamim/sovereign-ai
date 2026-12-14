# Data Collection CRUD

## Operational records

All endpoints require authentication, the relevant module permission, tenant-scoped database sessions, explicit tenant predicates, and audit events.

| Record | Read | Update | Delete behavior |
|---|---|---|---|
| Accounts | GET /api/v1/banking/accounts | PATCH /api/v1/banking/accounts/{id} | DELETE deactivates; no physical deletion |
| Transactions | GET /api/v1/banking/transactions | Immutable | Immutable; use an approved reversal/correction workflow |
| Compliance cases | GET /api/v1/compliance/cases | PUT /api/v1/compliance/cases/{id} | DELETE dismisses; retains case history |
| Support tickets | GET /api/v1/support/tickets | PUT /api/v1/support/tickets/{id} | DELETE closes; retains ticket history |
| Risk assessments | GET /api/v1/risk/assessments and detail | Immutable; create a replacement assessment and use human review | Immutable; retained for audit |
| Fraud cases | GET /api/v1/fraud/cases and detail | PUT /api/v1/fraud/cases/{id} | DELETE closes the investigation; retains history |
| Data imports | Summary/import history | Immutable source record | Immutable source lineage |

## Safety rules

- "Delete" on accounts, compliance cases, support tickets and fraud cases is a reversible business-state transition, not a physical row deletion.
- Transactions are financial evidence. Editing/deleting a posted transaction in place is prohibited; corrections must be represented by an independently authorized reversal/correction workflow with linked references and ledger controls.
- Risk assessments are versioned advisory evidence. Create a new assessment rather than rewriting a prior score. The existing human-review endpoint enforces maker-checker and independent validation rules.
- Fraud cases are investigations, not proof of fraud. Closing a case does not erase its evidence.
- Import jobs preserve source metadata and row outcomes; they are not deleted by this UI.
- All update/deactivation/closure actions are recorded in the immutable audit stream. Tenant row-level security and explicit tenant filters remain in force.

## Frontend

Data Collection List menus expose View, Edit and Archive for mutable operational records. Transaction and Risk Assessment rows remain read-only, with correction guidance displayed in their detail view. The Admin wildcard permission is still tenant-scoped; it does not bypass these domain invariants.
