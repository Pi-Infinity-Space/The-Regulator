# ADR-002: Local SQLite, PostgreSQL-ready ledger

## Status
Accepted

## Context
The local build must run without cloud infrastructure while preserving double-entry correctness.

## Decision
Use SQLite for local ledger execution and ship a PostgreSQL migration contract for production deployments.

## Consequences
The local implementation is deterministic and portable. Production remains responsible for PostgreSQL transactional isolation and managed HA.
