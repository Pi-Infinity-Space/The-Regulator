# ADR-001: Sidecar control plane

## Status
Accepted

## Context
Agent frameworks have incompatible in-process APIs, but nearly all can replace an OpenAI-compatible `base_url`.

## Decision
Implement the universal control plane as an OpenAI-compatible sidecar. LangGraph and AutoGen adapters sit above the same event and detection contracts.

## Consequences
The proxy works across frameworks immediately. Graph-introspective control requires later adapter-specific integration.
