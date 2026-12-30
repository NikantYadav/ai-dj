# Theory lessons: schema and sourcing rules

Each lesson is one JSON file, `djteacher/theory/lessons/<id>.json`. The ids follow
`T-CORE-01`, `T-EDM-01` and `T-BW-01`. The same no-invention rule as the drill catalogue
applies: **every factual claim, quiz answer and explanation must trace to a source that
was actually fetched and read**, with a verbatim quote copied from that page.

```jsonc
{
  "id": "T-BW-02",
  "track": "core" | "edm" | "bollywood",
  "title": "Keherwa and Dadra: the 8- and 6-beat cycles under Bollywood songs",
  "level": 1 | 2 | 3 | 4,          // 1 = first week, 4 = advanced
  "prerequisites": ["T-CORE-01"],   // theory lesson ids
  "skills": ["theory_rhythm"],      // from SKILLS below
  "summary": "2–3 sentences in plain English for a beginner DJ.",
  "sections": [
    {
      "heading": "What a taal is",
      "body": "Plain-language teaching text (Markdown allowed). Every factual sentence ends with a citation marker such as [s1]. Analogies or teaching framing that make no factual claim need none.",
      "claims": [
        {"text": "the factual claim as stated in body", "source": "s1",
         "quote": "verbatim text from the source that supports it (exact copy)"}
      ]
    }
  ],
  "dj_application": [
    {"text": "How this changes what you do in a mix. Cite a source [sN], OR mark it as an application by this course",
     "source": "s3" | null, "quote": "..." | null, "course_inference": true | false}
  ],
  "sources": [
    {"id": "s1", "url": "https://…", "title": "…", "publisher": "…",
     "kind": "academic" | "encyclopedia" | "educational" | "practitioner" | "manufacturer" | "reference",
     "accessed": "2026-12-28"}
  ],
  "quiz": [
    {"id": "q1", "type": "mcq" | "truefalse" | "multi",
     "question": "…",
     "options": ["…", "…", "…", "…"],   // truefalse: ["True", "False"]
     "answer": [1],                       // indexes of the correct options
     "explanation": "Why, with a marker such as [s1]",
     "source": "s1", "quote": "verbatim supporting text"}
  ],
  "practice": [
    {"id": "p1",
     "type": "listen" | "count" | "tap" | "mixxx_drill" | "analyse",
     "instructions": "Concrete steps on the learner's own library or in Mixxx",
     "folders": ["bollywood", "punjabi"],      // the learner's song folders this uses
     "drill_id": "L3.D9" | null,               // a catalogue drill this connects to
     "self_check": "How the learner knows they got it right (from the sources, or 'compare with ...')"}
  ],
  "caveats": ["Honest limits, e.g. where sources disagree or Western labels fit loosely"],
  "glossary": [{"term": "sam", "definition": "…", "source": "s2"}]
}
```

`SKILLS` are `theory_rhythm`, `theory_structure`, `theory_harmony`, `theory_sound`,
`theory_energy`, `theory_genre_edm`, `theory_genre_bollywood`, `theory_sets`.

## Sourcing rules

- Use reputable sources, in this order of preference:
  1. academic or encyclopedic sources (university pages, Britannica, peer-reviewed papers)
  2. established music education (Berklee, Native Instruments, Ableton's "Learning Music", Digital DJ Tips, Point Blank, Pioneer DJ)
  3. practitioners, labelled as such

  Prefer sources that are already in `reports/*.md` and `research_notes/` where they fit.
- `quote` must be copied exactly from the fetched page. Never write it from memory.
- Where sources disagree (for example, phrase length conventions), say so in `caveats` and teach both views.
- Never present a course inference as a sourced fact. Use `course_inference: true` and the label "application by this course".
- No vague numbers. A BPM range or similar figure needs a source, or it is left out.
- Quizzes test understanding, not trivia. Every answer must follow from a quoted source.
