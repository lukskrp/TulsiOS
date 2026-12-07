# ADR 0070: Starah learns rules, if you want it to

Status: accepted (2026-12-07). Builds on ADR 0011 (Starah) and ADR 0030 (Starah's own
rules). The plan for agents talking to agents and for agents from other machines is
recorded below and in Starah's DESIGN.md.

## Context

- **Feedback from a colleague who runs agents in containers on a NAS:**
  - they want visible, deliberate control over letting those agents into their other
    machines, and will not give them a whole network (Tailscale);
  - they want agents to talk to each other locally (A2A), with permissions built up
    interactively, like the early personal firewalls (ZoneAlarm, Norton): a small base,
    a question for anything new, rules that grow from the answers.
- **Starah already has most of that:** each agent is its own Linux user, levels decide
  what it may do on its own, and anything else becomes an Agent Request window (Reject
  by default). But every approval expires: a person who means "yes, always" answers
  again and again, or writes a Rhai rule by hand (ADR 0030).
- **Not everyone wants a program to remember their answers.**

## Decision

- **Learned rules, off by default.** A switch in Agent Privileges, "Remember my answers
  (learn rules)", or `starah learned on`. Turning it on or off asks for the administrator
  password.
- With it on, the Agent Request window adds **Deny Always** and **Allow Always** to
  Reject (still the default) and Allow Once, and **"Always" means**:
  - only this detail (the service, the package);
  - whenever this agent asks for this permission;
  - every permission of this kind (not for sensitive ones).
- **They are decided first after the forbidden class:** forbidden, then learned rules,
  then the person's Rhai script, then the level table. The most specific rule wins; at
  the same scope, deny.
- **Visible and revocable:** **Learned Rules…** lists them per agent, with how often and
  when each was last used; Forget one or all of an agent's. Off, they're kept but unused.
- **Audited:** each "always" answer, each decision a learned rule made (with its id), the
  switch and every Forget. Agents can't see or change learned rules.
- **Built in Starah** (policy engine, starahd's D-Bus API, the `starah` CLI, the
  session's windows), so it works wherever Starah runs, not only on TulsiOS.

### Planned next (Starah's DESIGN.md, "Planned")
- **A local A2A broker:** agents publish A2A cards to Starah; calling another agent's
  skill is a Starah permission (`org.starah.a2a.send`), asked the first time and
  learnable; agents can only reach each other through Starah.
- **Starah Gate** for agents on other machines:
  - machines pair like Bluetooth (code and fingerprint, administrator password), over
    mutual TLS with pinned keys, so being on the network grants nothing;
  - a paired machine's agent becomes a Starah principal with its own level (Observe by
    default) and learned rules;
  - it reaches only what is exposed, each asked the first time: MCP tools (tulsi-mcp),
    A2A tasks to local agents, folders shared by name, and commands run as its own
    sandboxed agent;
  - `starah-peer`, an OCI image, runs next to the agents on a NAS;
  - a Connections page shows paired machines and what their agents are doing, with pause
    and unpair.
- **Local and point-to-point, not an online service:** A2A is only the protocol. On one
  machine Starah is the hub; between machines it goes Gate to Gate, directly between
  paired machines, with no cloud relay, account or third party (Starah's DESIGN.md).

## Consequences

- People who want a quieter Starah get one, and can see exactly what they've allowed.
  People who don't turn it on see no change.
- A learned "Allow Always" is a standing approval: shown, forgettable, never reaching the
  forbidden class or the whole sensitive class.
- The gate and A2A will reuse the same requests, learned rules and audit, so remote and
  local agents are governed one way.

## Verification

- Starah: the policy engine's unit tests (39, eight of them for learned rules: scopes,
  precedence, deny always, off keeps but ignores, sensitive and forbidden limits,
  forgetting, the saved policy); starahd's tests; the session's model tests (24);
  Starah's VM test `checks.agents` with real systemd and polkit: "always" refused while
  off, Allow Always for a unit then no requests and the audit naming the rule, another
  unit still asking, Deny Always, Forget asking again, off surviving a restart.
- TulsiOS `checks.starah-setup`: learning on, the Agent Request window with Allow Always
  (screenshot), clicked; the same permission again approved with no window; the Learned
  Rules window (screenshot). `agent-gating`, `agent-activity` and `mcp` still pass.
