# FPS Lab implementation boundaries

- This is a standalone local approximation. Never label its physics, rating, records or qualification as official AGX results.
- Preserve the original public maps and official v2 reference. Record source identity and provenance when replacing or adding versions.
- Freeze all seat observations before collecting actions. Never expose enemy private HP, money or inventory as actor input.
- Preserve per-seat training integrity and the source snapshot matching each evaluated version. Record incomplete/faulted runs, and distinguish smoke tests from meaningful evaluation.
- Run relevant rule tests after changing the engine. Any GPU port requires comparison against the CPU reference before reporting speed or policy improvement.
- Registered Python policies are trusted local code only. Independent processes and timeouts are not an operating-system security sandbox; do not expose this server publicly.
- Keep user AGX exports, raw logs, custom policies and runtime records out of source commits/distribution by default. Selected generated local demo records may be packaged explicitly with their provenance.
- Do not train, deploy to AGX, publish this service, or modify the group's course repository merely because someone inspects this local project.
