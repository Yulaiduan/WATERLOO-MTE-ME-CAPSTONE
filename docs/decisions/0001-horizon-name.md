# Horizon project name

Recorded by Andy Zhang with Codex on 2026-12-12. The source is Andy's development naming instruction on that date and the [registration summary](../../README.md).

Use **Horizon** in new technical writing, diagrams, dashboard titles and development directories. Use lowercase `horizon` for the Jetson hostname and SSH alias. A revision belongs in a separate field when the team identifies a specific hardware revision. The development root is `Horizon/` on both the workstation and the Jetson.

The Fall 2026 proposal called the project **CAMEL**, short for Controlled Active-Suspension Mobility for Extreme Landscapes. Both names refer to the same University of Waterloo ME 481/482 Group 40 project. The name change leaves design approvals, partner permissions, measured results and the status of proposed interfaces unchanged.

## Reading older material

- Search both names when tracing a requirement or reproducing a dated result. Keep the original title in citations. Registration records, contribution history, versioned research scripts, plots and exported PDFs can retain the original wording.
- Keep the repository URL, checkout location and existing links stable. The [setup guide](../setup.md) uses `CAMEL_PYTHON` and `CAMEL_BASE_REF` because those are the environment variables read by the Git hooks.
- The [Controls Lab](../../users/yulai-duan/experimental-apps/controls-lab/README.md) keeps the `camel-controls` model identifiers so saved setups remain readable. The updated display name does not change equations, units or the import format.
- Identify actual bench observations separately from the [proposed control architecture](../../context/users/yulai-duan/2026-11-19-standing-control.md). A working USB link alone cannot validate an IMU, a closed-loop controller or a complete robot.
