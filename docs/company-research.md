# Independent company-aligned research: ShiftRelay / safe relief gate

## Public company context, researched 30 December 2026

Shramii is a field-workforce and HRMS product for security, facility management and manpower teams, not a consumer appliance-repair company. Its public [home page](https://shramii.com/) describes supervisors repeatedly contacting workers, last-minute absences, confirmation through basic-phone IVR, coverage alerts and workforce dashboards. The [company profile](https://shramii.com/company-profile) describes a live view of staff/sites, role-scoped access and local-language training. The [pricing and product comparison](https://shramii.com/pricing) describes pre-shift readiness alerts, predictive shift optimization and automatic reliever functionality. The [about page](https://shramii.com/about) confirms the field-workforce/HRMS focus. The public blog URL returned a client-rendered shell and no individual articles were independently accessible; no article content is invented.

**Why this extension matters:** the repair assignment is analogous to confirming tomorrow's workforce shifts. Shramii already advertises automated replacement; a plausible additional engineering contribution is an auditable eligibility gate and coverage optimizer that can sit before an existing dispatch/reliever system. We do **not** claim that the company lacks these checks, that its present algorithm is unsafe, or that we know its internal APIs.

## Prototype

An independently implemented, deterministic graph-matching module accepts unfilled posts and candidate relief workers. No LLM can authorize employee assignments.

- Explicit accepted availability, tenant boundary, clearance for the client site and role qualification.
- Offer expiry, arrival feasibility, configurable rest and hour caps, overlap and opt-out checks.
- Priority-ordered maximum matching, each reliever at most once; an augmenting path can reassign a flexible candidate to preserve coverage elsewhere.
- Unassignable posts go to a supervisor queue. No invented availability. The 11-hour rest / 12-hour illustrative work cap are configurable experiment assumptions, not labor-law assertions.
- Integrates conceptually with existing readiness/IVR signals, dispatch and reporting, but never connects to Shramii's private platform.

## Reproducible experiment

`python shift_guard.py` produces [actual result JSON](../results/shift_guard.json). 30 fixed synthetic random scenarios, each containing 500 planned posts at 20 mock sites, 60 vacancies and 100 potential relievers. This is a stress test, not customer data.

| Allocator | Assigned | Safely covered / 1,800 | Unsafe | Requires review | Critical safely covered |
|---|---:|---:|---:|---:|---:|
| Naive unscreened FIFO (illustrative, deliberately weak) | 1,800 | 30 | 1,770 | 1,770 | 5 |
| Strict eligibility + greedy | 707 | 707 | 0 | 1,093 | 204 |
| Strict eligibility + matching | 738 | 738 | 0 | 1,062 | 208 |

Matching recovered **31 additional safe assignments (+4.38% relative to safe greedy)** without any rule violations in these fixtures. Critical safe coverage improved by four assignments. 1,062 remain unresolved due to eligibility constraints and deliberately limited/synthetic availability; there is no additional evidence for production accuracy, efficiency, or actual customer impact.

Counterexample tested: post A can use a flexible or a restricted reliever; post B can use only the flexible reliever. Greedy consumes the flexible worker first and leaves B empty; augmenting-path matching covers both. Tests also exercise all ten eligibility gates and thirty scenario seeds.

## Integration proposal
A readiness event arriving from an authenticated provider updates worker intent, never attendance or payroll automatically. Versioned confirmed shifts and explicit worker acceptance become inputs to the eligibility gate. The service proposes a reservation, verified under transaction with row-level locks and uniqueness; failure leaves it pending and alerts the supervisor. Human overrides require reason and authorized role. Voice confirmation does not prove actual arrival, location or identity: preserve the existing location/attendance checks.

Pilot evaluation (future): time to safe cover, uncovered post minutes, rule violations, supervisor escalation and worker complaints, measured against a genuine approved baseline, with consented/localized prompts and no employee-level performance assumptions.
