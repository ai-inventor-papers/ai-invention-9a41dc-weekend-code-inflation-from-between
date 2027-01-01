# Prompts

Complete, auto-generated record of **every prompt the AI Inventor system gave each agent** across this run — generated at repository-upload time so it captures all steps. For the full conversation (assistant turns, thinking, tool calls and results) see the sibling `../messages/` folder.

- Run: `run_3WUWoNiyhC3Y` — Weekend code inflation from between-asker composition

Each prompt is labelled by type and timestamped, with its full untruncated body:

- **SYSTEM-USER** — the pipeline-generated role/instruction prompt placed in the user slot.
- **HUMAN-USER** — the task / human-typed message into the agent stream.
- **SKILL-INPUT** — a skill the agent loaded; its `SKILL.md` instructions, verbatim.

Layout mirrors the run's module tree: one folder per high-level phase, a `round_N/` per iteration where the phase iterates, then each module — a single-task module is one `.md` file, a parallel module (gen_plan / gen_art / gen_viz / gen_demo_art) is a folder with one `.md` per task.

## Index

- **1. create_idea** — `hypo_loop`
  - round_1
    - `chat/prompts/1_create_idea/round_1/1_gen_hypo.md` — 8 prompts
    - `2_choose_idea/` — 4 task(s)
      - `chat/prompts/1_create_idea/round_1/2_choose_idea/choose_idea.md` — 7 prompts
      - `chat/prompts/1_create_idea/round_1/2_choose_idea/draw_figure_v1_134ca315.md` — 4 prompts
      - `chat/prompts/1_create_idea/round_1/2_choose_idea/draw_figure_v2_a2c3e9d4.md` — 4 prompts
      - `chat/prompts/1_create_idea/round_1/2_choose_idea/draw_figure_v3_359fea9b.md` — 5 prompts
  - round_2
    - `chat/prompts/1_create_idea/round_2/1_gen_hypo.md` — 9 prompts
    - `2_choose_idea/` — 4 task(s)
      - `chat/prompts/1_create_idea/round_2/2_choose_idea/choose_idea.md` — 8 prompts
      - `chat/prompts/1_create_idea/round_2/2_choose_idea/draw_figure_v1_719250e5.md` — 5 prompts
      - `chat/prompts/1_create_idea/round_2/2_choose_idea/draw_figure_v2_f836cf8f.md` — 5 prompts
      - `chat/prompts/1_create_idea/round_2/2_choose_idea/draw_figure_v3_89966aa7.md` — 5 prompts
- **2. test_idea** — `invention_loop`
  - round_1
    - `chat/prompts/2_test_idea/round_1/1_gen_strat.md` — 1 prompt
    - `2_choose_strategy/` — 4 task(s)
      - `chat/prompts/2_test_idea/round_1/2_choose_strategy/choose_strategy.md` — 6 prompts
      - `chat/prompts/2_test_idea/round_1/2_choose_strategy/draw_figure_v1_e62e5702.md` — 8 prompts
      - `chat/prompts/2_test_idea/round_1/2_choose_strategy/draw_figure_v2_f3c0da0c.md` — 8 prompts
      - `chat/prompts/2_test_idea/round_1/2_choose_strategy/draw_figure_v3_cf790ad1.md` — 9 prompts
  - round_2
    - `chat/prompts/2_test_idea/round_2/1_gen_strat.md` — 2 prompts
    - `2_choose_strategy/` — 4 task(s)
      - `chat/prompts/2_test_idea/round_2/2_choose_strategy/choose_strategy.md` — 12 prompts
      - `chat/prompts/2_test_idea/round_2/2_choose_strategy/draw_figure_v1_2930fd24.md` — 7 prompts
      - `chat/prompts/2_test_idea/round_2/2_choose_strategy/draw_figure_v2_90350cbc.md` — 6 prompts
      - `chat/prompts/2_test_idea/round_2/2_choose_strategy/draw_figure_v3_9cd3635e.md` — 6 prompts
    - `3_gen_plan/` — 3 task(s)
      - `chat/prompts/2_test_idea/round_2/3_gen_plan/gen_plan_experiment_1.md` — 1 prompt
      - `chat/prompts/2_test_idea/round_2/3_gen_plan/gen_plan_experiment_2.md` — 1 prompt
      - `chat/prompts/2_test_idea/round_2/3_gen_plan/gen_plan_experiment_3.md` — 2 prompts
    - `4_gen_art/` — 3 task(s)
      - `chat/prompts/2_test_idea/round_2/4_gen_art/gen_art_experiment_1.md` — 24 prompts
      - `chat/prompts/2_test_idea/round_2/4_gen_art/gen_art_experiment_2.md` — 20 prompts
      - `chat/prompts/2_test_idea/round_2/4_gen_art/gen_art_experiment_3.md` — 15 prompts
    - `chat/prompts/2_test_idea/round_2/5_choose_artifacts.md` — 10 prompts
  - round_3
    - `chat/prompts/2_test_idea/round_3/1_gen_strat.md` — 3 prompts
    - `2_choose_strategy/` — 4 task(s)
      - `chat/prompts/2_test_idea/round_3/2_choose_strategy/choose_strategy.md` — 4 prompts
      - `chat/prompts/2_test_idea/round_3/2_choose_strategy/draw_figure_v1_cd8b1249.md` — 5 prompts
      - `chat/prompts/2_test_idea/round_3/2_choose_strategy/draw_figure_v2_a2e66007.md` — 7 prompts
      - `chat/prompts/2_test_idea/round_3/2_choose_strategy/draw_figure_v3_b77b5ff7.md` — 7 prompts
    - `3_gen_plan/` — 3 task(s)
      - `chat/prompts/2_test_idea/round_3/3_gen_plan/gen_plan_experiment_1.md` — 1 prompt
      - `chat/prompts/2_test_idea/round_3/3_gen_plan/gen_plan_experiment_2.md` — 1 prompt
      - `chat/prompts/2_test_idea/round_3/3_gen_plan/gen_plan_experiment_3.md` — 2 prompts
    - `4_gen_art/` — 3 task(s)
      - `chat/prompts/2_test_idea/round_3/4_gen_art/gen_art_experiment_4.md` — 11 prompts
      - `chat/prompts/2_test_idea/round_3/4_gen_art/gen_art_experiment_5.md` — 12 prompts
      - `chat/prompts/2_test_idea/round_3/4_gen_art/gen_art_experiment_6.md` — 20 prompts
    - `chat/prompts/2_test_idea/round_3/5_choose_artifacts.md` — 6 prompts
- **3. paper** — `paper`

Not included: the steps whose results are not published.
