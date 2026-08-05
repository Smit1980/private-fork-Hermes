# Real Session: Multi-Lead Qualification (Ульян + Вася)

**Date:** 2026-07-21
**Source:** Telegram DM
**Status:** Согласие получено, handoff не завершён

## Qualification Answers (raw)

```
1 Ульян 2. Риелтор 3. Телеграм1 Вася 2. Риелтор 3. Телеграм
```

Two full qualification sets concatenated with no separator. First name = Ульян, second = Вася. Both риелтор, both from Telegram.

## Handling

- **Current user:** Ульян (first name) — full welcome card with ROI presented
- **Secondary user:** Вася — noted but NOT presented with a separate ROI card
- Memory: only Ульян saved (memory was full, Вася skipped)

## ROI Used (for Ульян)

- Часов в неделю: 15 (оценка — стандартная загрузка риелтора)
- Ставка: 120 000 ₽/мес (~750 ₽/ч)
- Затраты сейчас: 15 × 750 × 4 = 45 000 ₽/мес
- Экономия/мес: ~42 500 ₽
- Экономия/год: ~510 000 ₽

## Returning User Pattern

User (Ульян) later sent `/start` again while mid-funnel at the "согласие на передачу" step (had given contact @assas but not yet consented to handoff). Memory had no status field — only имя + сфера + источник. Result: treated as new lead (full restart of funnel). Lesson: memory should be updated with status after qualification, not just after handoff.

## Notes

- Multi-lead qualification messages are rare but possible (testing, proxy submissions)
- The compact-answer parser must handle concatenated sets (split by digit is not enough when digits mark the *start* of each set)
- Mid-funnel returns without a saved status should trigger "Готовы продолжить?" rather than restarting the funnel
- Ульян provided contact @assas before the `/start` reset, but the contact was lost on restart — the "consent to share" screen never got a response
