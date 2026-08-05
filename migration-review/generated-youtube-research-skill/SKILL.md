---
name: youtube-research-monitor
description: "Monitor selected YouTube channels, retrieve only relevant transcripts, and turn them into evidence-led actions for Denis's club, corporate learning, AI business practice, and personal content."
---

# YouTube Research Monitor

Use this skill only for the channels listed in `channels.json`, or for a
YouTube source explicitly supplied by Denis. The goal is a compact decision
brief, not a general video summary.

## Cost-aware workflow

1. Run `scripts/collect_youtube_transcriptapi.py --group <news|practice|analytics>`.
   It provides a short list of new public uploads and maintains a pending
   queue. If `videos` is empty, return no user-facing message.
2. Start from title, description, publication date, and available chapters.
   Reject generic news, hype, and repeats before requesting a transcript.
3. For a potentially useful video, resolve this skill directory and run
   `python scripts/fetch_youtube_transcript.py <video_id> --timestamps --format markdown --preview-chars 16000`.
   If a transcript is unavailable, use public metadata and clearly label the
   conclusion as preliminary.
4. For long transcripts, isolate the 2-4 relevant fragments first. Do not
   summarise a long video from memory or invent timestamps.
5. Cross-check material claims that affect a decision against the primary
   source named in the video whenever practical.
6. Save a short source record: channel, title, URL, date, analysed fragments,
   tags, and the decision. Then run the `ack_command` from the collector for
   every video assessed, including rejected ones. This prevents repeats while
   keeping unprocessed items pending after an interrupted run.

## Relevance test

Keep a video only if it gives a concrete and reasonably transferable insight
for at least one direction:

- Club "AI in Education": programme, learning format, community, teacher or
  expert practice;
- corporate learning / DPO: a capability, workflow, case, or offer that can
  be adapted for a client programme;
- AI in business: a measured use case, operating workflow, implementation
  lesson, tool comparison, or a client opportunity;
- Denis's content and personal brand: a timely, original, evidenced idea that
  can become a post only after separate approval.

Reject videos that are only tool announcements, generic motivation, unverified
income claims, or a repeat of an already saved insight. A video may be useful
for awareness but must not be presented as a proven business case.

## Output

Use Russian and Telegram Rich formatting. Begin with one sentence: whether
there is anything worth Denis's attention. Do not send an empty report.

For each selected video:

**<title>**
<channel> | <publication date> | [Видео](<url>)

- **Суть:** 1-2 sentences, fact separated from interpretation.
- **Что применить:** exactly one concrete adaptation for the club, corporate
  training, a business process, or content.
- **Доказательство:** timestamped fragment or a note that only metadata was
  available.
- **Ограничение:** what is not yet proven, cost/risk, or why it may not fit.
- **Действие:** `сохранить`, `исследовать`, or `подготовить черновик`.

End every digest with:

**Приоритет на неделю**
1. One action that has the highest practical value.
2. One item to watch, not act on yet.

Never publish a post, contact a person, alter a calendar, or create a new
automation from a video without Denis's explicit confirmation.

## Source and transcription rules

- Prefer the existing `TRANSCRIPTAPI_API_KEY` for YouTube transcripts.
- The existing `GROQ_API_KEY` is for audio/voice transcription and is not a
  substitute for YouTube channel discovery.
- Never print API keys or copy them into skills, reports, or repository files.
- If transcript retrieval fails, do not download or bypass access restrictions;
  report the source as unavailable and continue with the next video.


