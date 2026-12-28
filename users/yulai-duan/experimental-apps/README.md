# Yulai Duan — experimental apps and toolkits

These experimental tools use analytical or simulated models. Canonical robot validation is pending.

Create one folder per tool using the [app template](../../_template/experimental-app/README.md).
Keep app-specific context with that app and link it from this index.
Follow the [experimental app workflow](../../README.md), including applicable
engineering gates and a project-local restart launcher for any localhost server.

| App | Purpose | Status | Verified startup |
| --- | --- | --- | --- |
| [Controls Lab](controls-lab/README.md) | Simple control architecture, leg gains and inherited chassis stiffness | Analytical; source parity and browser interactions checked | Standalone HTML; [GitHub Pages](https://yulaiduan.github.io/WATERLOO-MTE-ME-CAPSTONE/users/yulai-duan/experimental-apps/controls-lab/) |
| [Block-descent study](block-descent-study/README.md) | Passive single-leg block-height, heave and profile studies | Experimental; 43 contact runs and profile checks reproduced | Batch scripts verified; no localhost server |
| [HORIZON base control](horizon-base/README.md) | Motor-off C controller, MuJoCo LQR/MPC and [parallel tasks](horizon-base/tasks.md) | Steering and support checks open | Python 3.11 and C11, offline replay |
