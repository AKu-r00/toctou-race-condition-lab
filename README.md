# RaceLab — Transaction Integrity & TOCTOU Security

**NOVA TECH is a local e-commerce application and security research lab built around concurrency-safe checkout, database invariants and defensive verification.**

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-ORM-D71F00)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-Testing-0A9EDC?logo=pytest&logoColor=white)

[Overview](#overview) · [Architecture](#architecture) · [Transactional safeguards](#transactional-safeguards) · [Database](#data-model) · [Validation](#validation) · [Local secure deployment](#local-secure-deployment)

## Overview

A checkout is more than a form submission. It connects shared data: a shopping cart, inventory, a balance, and a record of payment. Under concurrency and failure, the application must preserve consistency across those resources.

RaceLab uses a realistic local storefront to study transaction integrity and TOCTOU (Time-of-Check to Time-of-Use) risk. The primary application implements server-side business validation and PostgreSQL-backed safeguards. A separate local research variant exists for controlled educational comparison; it is not intended for deployment.

The security objective is to preserve business invariants even under concurrent requests, rather than relying solely on browser controls or a successful HTTP response.

### Application features

| Area | Functionality |
|---|---|
| Storefront | Catalog, product information, categories, local images |
| Accounts and sessions | User accounts, session management and access ownership |
| Shopping | Cart, inventory, quantities and server-generated pricing |
| Payments | Fictional wallet, checkout, paid-order history |
| Persistence | PostgreSQL, SQLAlchemy, Alembic migrations |
| Security | Transactional consistency, optimistic versions, immutable snapshots, idempotence and audit records |
| Validation | Python backend tests, frontend recovery tests and local Docker workflow |

No real card payments or production financial data are involved.

## Architecture

```mermaid
flowchart TB
    USER["Local browser"]
    UI["NOVA TECH storefront and documentation"]
    API["FastAPI application"]
    SRV["Business services and authorization"]
    SEC["Secure transactional checkout"]
    ORM["SQLAlchemy"]
    DB[("PostgreSQL")]
    AUDIT["Backend JSON logs and audit events"]
    MIG["Alembic migrations"]
    TEST["Isolated test environment"]

    USER --> UI --> API --> SRV --> SEC --> ORM --> DB
    SRV --> AUDIT
    SEC --> AUDIT
    MIG --> DB
    TEST -. "Validation" .-> SRV
    TEST -. "Database constraints" .-> DB
```

### Responsibilities

| Layer | Source area | Role |
|---|---|---|
| API and routing | `app/main.py`, `app/schemas.py` | Application interface and validated data models |
| Domain services | `app/services.py` | Business processing and secure state changes |
| Data access | `app/db.py`, `app/models.py` | Database access and relationships |
| Security | `app/security.py` | Session and authorization controls |
| Observability | `app/observability.py` | Structured event context and backend logging |
| Browser interface | `app/templates/`, `app/static/` | Storefront, visual feedback and local assets |
| Schema evolution | `migrations/` | Reproducible schema and integrity constraints |
| Operations and verification | `scripts/`, `tests/` | Local operation and regression checks |

The project contains a dedicated local research component, separate from the primary secured checkout. Its operation is not detailed in this public overview.

## Transactional safeguards

The central property is that a completed order, its payment and its financial state must agree. A previously valid observation must not be treated as authorization after the shared state has changed.

```mermaid
flowchart LR
    A["Trusted server-side business state"] --> B["Protected transaction"]
    B --> C["Validate stock, balance and ownership"]
    C --> D["Consistent order and payment records"]
    D --> E{"Database invariants satisfied?"}
    E -->|"Yes"| F["Commit"]
    E -->|"No"| G["Reject and roll back"]
```

| Control | Purpose |
|---|---|
| PostgreSQL transaction boundary | Commit related state changes consistently |
| Row-level locking | Coordinate access to critical business state |
| Optimistic version counters | Identify stale ORM-level state |
| Server-side pricing | Prevent browser values from deciding the actual total |
| Nonnegative balance and stock | Enforce fundamental database constraints |
| Idempotent payment | Avoid duplication of a logical payment |
| Immutable order snapshots | Preserve the recorded state of completed orders |
| Deferred integrity checks | Verify agreement between the order, its lines and payment at commit |
| Ownership checks | Limit access to records belonging to the authenticated user |

Pessimistic and optimistic mechanisms are complementary. Version counters are not protection against arbitrary SQL writes, and a row lock is not an unrestricted substitute for a well-defined transactional service boundary.

### TOCTOU as a design problem

TOCTOU is a class of time-dependent consistency bugs: a decision based on mutable state can become invalid before the state is used. A payment workflow needs coherent synchronization, validation and commit behavior across all related data.

The engineering contribution is the defense-in-depth model: a service-level transaction, business validations, database constraints and outcome verification. This overview deliberately focuses on the secure system rather than step-by-step exploitation.

## Data model

```mermaid
erDiagram
    USERS ||--|| CARTS : owns
    USERS ||--|| WALLETS : owns
    USERS ||--o{ AUTH_SESSIONS : opens
    USERS ||--o{ ORDERS : owns
    USERS ||--o{ AUDIT_LOGS : generates
    USERS ||--o{ PAYMENTS : makes
    CATEGORIES ||--o{ PRODUCTS : groups
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : references
    ORDERS ||--|{ ORDER_ITEMS : preserves
    PRODUCTS ||--o{ ORDER_ITEMS : references
    ORDERS ||--|| PAYMENTS : settled_by
```

Monetary amounts use integers representing centimes of MAD, avoiding floating-point rounding in financial calculations. The database uses foreign keys, uniqueness constraints, version counters and nonnegative stock/balance constraints.

| Migration | Purpose |
|---|---|
| `0001_schema` | Explicit schema and indexes |
| `0002_invariants` | Immutable financial snapshots and deferred cross-record consistency checks |

Read [DATABASE.md](DATABASE.md) for the documented database guarantees and their limitations.

## Application security and observability

- Argon2 password hashing and HttpOnly session cookies.
- Allowed-host and origin checks, CSP and other browser security headers.
- Owner-scoped order and payment-reference access.
- Backend JSON logs and database audit records with request identifiers and UTC timestamps.
- Localhost service exposure by default; PostgreSQL is not published as a host port.
- Fictional accounts and balances, not real payments.

See [SECURITY.md](SECURITY.md). These controls are documented from the source repository's security and database descriptions. They are not claims of comprehensive production readiness.

## Validation

The repository includes:

| Verification area | Repository evidence |
|---|---|
| Backend | `tests/test_backend.py` and supporting test configuration |
| Browser state and recovery | `tests/store-recovery.test.cjs` |
| Static checks | `scripts/check_static.py` |
| Local workflow | `Validate.cmd` and supporting validation script |
| Isolated database test environment | Docker test profile documented by the original README |

Tests are described as using an isolated PostgreSQL schema. Their output can be stored in the project's test-results directory. No current JUnit result or test run was available in the repository review; this README therefore does not invent a passing test count or claim a new regression result.

Recommended acceptance criteria: legitimate transactions remain functional, invalid financial state is rejected, duplicate logical payments are prevented, and database consistency is preserved under concurrent access and failure.

## Local secure deployment

The primary secured storefront is intended for a developer's own machine. With Docker Desktop running, the documented default local configuration is:

```sh
docker compose up --build -d --wait
```

The default secured storefront is documented at `http://127.0.0.1:8000`. Keep the system local and use synthetic data. The separate research variant is not part of these instructions.

```sh
docker compose logs --tail 100 web
docker compose stop
```

The existing Docker volume and migration history retain application data; do not reset or downgrade them unless you intentionally want to change that state.

## Repository structure

```text
.
├── README.md
├── DATABASE.md
├── SECURITY.md
├── app/
│   ├── Services and API
│   ├── Models, schemas and database access
│   ├── Security and observability
│   ├── templates/
│   └── static/
├── migrations/
│   └── versions/
├── scripts/
├── tests/
├── test-results/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── Additional local research documentation
```

## Limits and research scope

The secure storefront and research environment were designed for local testing. They are not a production financial system. Database invariants provide specific guarantees under the documented service and database trust model; they do not replace independent authorization, testing, backup and operational review.

The original local research code should not be exposed as an internet-facing service. The portfolio focus is transactional integrity, remediation and defensive validation.

## Author

**Mahdi KAJJAR**

Application security · Full-stack development · PostgreSQL · Concurrency control · Defensive engineering
