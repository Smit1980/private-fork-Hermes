---
name: agentskill-discovery
description: "Find a narrowly scoped skill on agentskill.sh before designing a complex new workflow, integration, or specialist task."
---

# AgentSkill Discovery

Use this skill when a task is complex, unfamiliar, specialist, or would
otherwise require a new integration, a large amount of custom code, or a new
agent. Do not use it for simple assistant tasks, known routines, or a request
that can be completed with an already active local skill.

## Workflow

1. State the concrete task in one sentence and identify the platform:
   Hermes/OpenClaw, Codex, a browser workflow, or a standalone service.
2. Search `https://agentskill.sh/` using the task terms and the target
   platform. Prefer a narrow skill over an all-purpose bundle.
3. Review at most three candidates. Check the stated scope, dependencies,
   permissions, quality score, security score, maintenance date, and whether
   it is actually compatible with the target platform.
4. Reject a candidate that asks for unnecessary secrets, broad filesystem
   access, unreviewed shell execution, or adds a large persistent toolset for
   a one-off need.
5. Present the best candidate in a short recommendation: link, what it solves,
   risks, setup needed, and whether an existing local skill is simpler.
6. Do not install, enable, copy secrets into, or permanently load a discovered
   skill without Denis's explicit approval. If approved, install one skill,
   test it on a narrow task, and keep it disabled outside that workflow when
   possible.

## Cost rule

Do not load a full catalogue or several broad skills into the session. Search
first, then activate only the selected narrow skill for the current task.

## Telegram output

Use a compact Rich message:

**Найден skill**

- **Задача:** <one sentence>
- **Вариант:** [<name>](<link>)
- **Зачем:** <one sentence>
- **Проверка:** качество <score>, безопасность <score>, зависимости <short list>
- **Риск:** <one concrete risk>
- **Решение:** `подключить` / `не подключать`
