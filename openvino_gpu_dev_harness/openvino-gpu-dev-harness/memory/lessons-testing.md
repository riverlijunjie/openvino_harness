# Correctness, testing and code checks

### L-TEST-01 Greedy output is not a strict-equality criterion
tags: accuracy, genai, greedy
Symptom: GenAI greedy output ON vs OFF diverged after a few dozen tokens on some prompt (raw OV logits were a near-tie at that step).
Action: Do not make "end-to-end greedy output is identical" a mandatory criterion in the design; use the teacher-forced perplexity difference + top-1 agreement rate + tie analysis instead. State small sample sizes as a limitation.
Source: distilled from earlier harness runs (measured)

### L-TEST-02 Unit tests and regression
tags: gtest, clang-tidy
Action: Model tests for a new primitive on the neighboring tests of the same kind (e.g. FC tests). The `GTEST_SKIP` pattern triggers clang-tidy warnings; when neighboring files have the same warnings, explain it in the report instead of forcing a change. Report both the new tests and the full regression run with pass/fail counts.
Source: distilled from earlier harness runs (code verification reports)

### L-TEST-03 Checks that were not done must be stated
tags: validation, limitation
Action: List every check not performed in the limitations, item by item: a true Release build, peak memory (when only the current allocation was measured), hardware counters, broader quality benchmarks, etc.; never write them up as passed.
Source: distilled from earlier harness runs

### L-TEST-04 Verify clang-tidy is really checking by injecting a known violation
tags: clang-tidy, static-analysis, verification
Symptom: Because of filter regexes, missing headers or mismatched compile flags, clang-tidy can silently skip checks and still exit 0, producing a false "zero warnings".
Action: Before the full scan, temporarily inject a deterministic minor violation into the .cpp under test (e.g. a lowercase float suffix `0.5f`), confirm that readability-uppercase-literal-suffix fires, revert immediately, then run the full scan and verify zero warnings. If the injection is done in a copy, the compdb entry must point to the copy (otherwise the original is checked and the test passes falsely). Headers need an explicit `--header-filter` (the default does not work with absolute paths, and warnings in headers are missed otherwise).
Source: distilled from earlier harness runs (code verification reports)
