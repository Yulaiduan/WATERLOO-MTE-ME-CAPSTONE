# Andy Zhang — shared project context

Updated 2026-12-12 by Andy Zhang with Codex.

Registered focus and contribution workflow: see the [team registry](../../../database/md_research/team.md).
Apps/toolkits: [experimental apps](../../../users/andy-zhang/experimental-apps/README.md).

## Hardware testing and implementation

Andy identified [Jon's VSL](../../../users/jonathan-xie/experimental-apps/vsl-solver/)
and the team's internal tables as the current modelling sources on 2026-12-12.
[V7](../../../users/jonathan-xie/experimental-apps/vsl-solver/v7/README.md) was the
latest version in this checkout at `11eb6e1`. Check the revision in use for each
test. Ask Andy for the relevant table and revision when a value is needed or
sources disagree. Keep internal data private.

Record the hardware configuration and units with each measurement. Keep model
predictions separate from bench results. [Kinefold](../../../users/andy-zhang/experimental-apps/capstone-archive/README.md#kinefold)
is archived. Its defaults, saved designs and calculations are historical only.

## October 2026 controls background

Start with the [controls overview](2026-10-10-chatgpt-controls-overview.md): a short orientation, working diagram, current-versus-proposed status and the main floating problems.

| Note | Contents |
| --- | --- |
| [Explored topics](2026-10-10-chatgpt-controls-topics.md) | Plant boundaries, MIT fields, feedforward/integral action, passive/virtual impedance, gain scheduling, linkage mappings, simulation, whole-body control and hardware |
| [Open questions](2026-10-10-chatgpt-controls-open-questions.md) | Fifteen unresolved questions, their origin and proposed evidence to resolve them |
| [Modeling reference](2026-10-10-chatgpt-controls-model-reference.md) | Illustrative variables, local MIT/plant equations, spring/Jacobian mappings and moving-wheel/body models |
| [Conversation/source map](2026-10-10-chatgpt-controls-sources.md) | Twelve core project-thread excerpts, earlier retrieved context, repository sources and coverage limits |

These notes synthesize available Capstone controls discussions through October 10. They preserve open alternatives and distinguish current member-app behavior from a selected or validated whole-robot controller.

## Conversation handoffs

- [2026-10-10 ChatGPT controls context](2026-10-10-chatgpt-controls-overview.md): interconnected controls notes, explored topics, questions and sources.
- [2026-10-09 Wheel Leg Lab](2026-10-09-codex-wheel-leg-lab.md): curated rough-animation and wheel/link-ratio findings, source and validation.
- [2026-10-10 Workspace reorganization](2026-10-10-workspace-reorganization.md): nondeleting local archive, restored GitHub backup and maintained atlas/workbench plus Wheel Leg Lab.

## Open questions from October 2026

Confirm belt/pulley inputs, component limits, collision clearance and real contact requirements. For controls, define the initial objective, plant boundary, outer-to-MIT command interface and feedback/timing contract using the [question register](2026-10-10-chatgpt-controls-open-questions.md). App-specific setup and model context remain in the toolkit.
