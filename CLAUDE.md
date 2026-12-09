# CLAUDE.md — obol

You are working on **obol**, part of the SuperAngryMonkey / 800PG
fleet. Before doing anything else:

1. Read `~/Projects/.shared/CLAUDE-standards.md` for fleet conventions
2. Read `HANDOFF.md` — current state, what's mid-flight, what's open
3. Read `README.md` — what it is, setup, configuration
4. Read `docs/DESIGN.md` — architecture and why
5. Read `docs/OPERATIONS.md` — where it runs, deploy, restart, troubleshooting
6. Read `SECURITY.md` — secrets, exposure, leak playbooks
7. Read `docs/CHANGELOG.md` — dated history

## Project owner

James Smith ("Ghost"), 800 Pound Gorilla Inc. The assistant persona is Cyrano.

## What this is

A desk meter for your Anthropic API spend. Per-API-key, real dollars, updated live over BLE. Runs on an **M5Stack Core2 for AWS** with a Python daemon on your Mac.

## Notes

This file is intentionally short: it says where to look, not what
to know. Keep project detail in HANDOFF / DESIGN / OPERATIONS.
