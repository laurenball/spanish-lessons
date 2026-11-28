# Spanish lessons

This is a small project I built to help with learning a new language. It gives you a new lesson every day,
using conversation to teach you the language in the context of how it is actually used, as well as key
cultural elements that are important shared context between people who speak the language. You practise
both reading and listening, with the English translation close by to keep you moving through the lesson,
which keeps the cognitive load manageable for everyday use. You can click on any word or highlight any
phrase to see its meaning and any context you need.

The app, *Español del día*, is for learning Spanish, focusing on the Argentinian (Rioplatense) dialect and including Mexican
Spanish, as well as neutral Spanish.

**How it works, briefly:** each morning a background job on your Mac asks Claude to write the day's
lesson as structured data, built around the words you've marked as unknown and the level you've been
reading at. A local, open-source voice model reads every line aloud, and the lesson opens as a small web
page on your own computer. Your words and progress stay on your Mac. You can set it up yourself in a few
commands: see [How it works](#how-it-works) and [Set it up on your own computer](#set-it-up-on-your-own-computer).

I've also built a similar app for a beginner learning **Chinese**, which includes teaching commonly used
phrases from ancient texts that most people know and use in everyday life:
[chinese-lessons](https://github.com/laurenball/chinese-lessons).

---

## A lesson

### The conversation

Each lesson is a short scene from an ongoing story. Juli, a barista and design student from Buenos Aires,
speaks Rioplatense Spanish, with *vos*, *che* and lunfardo (Buenos Aires slang). Mateo, who has just moved
from Guadalajara, speaks neutral Latin American Spanish and now and then a Mexican expression. Don Rubén at
the corner kiosco and Juli's roommate Caro drop in. The story carries on from day to day, with scenes from
everyday life in Buenos Aires.

<img src="docs/screenshots/lesson.png" width="720" alt="The top of a lesson: date, title, scene, buttons, and the first two lines of dialogue with an English translation and a marked phrase">

- 🔊 Every line can be played aloud, or the whole conversation at once, with a pause button.
- **English** shows the translation under each line (or tap EN on a single line).
- **Neutral** shows a neutral-Spanish version of every Rioplatense line, so you can see *vos querés* and
  *tú quieres* side by side.
- **Resaltar lunfardo** underlines the slang in the dialogue.

### Tap a word or select a phrase

Click any word you don't know and it's highlighted and explained in the context of that sentence, with
its register (neutral, Rioplatense, lunfardo, colloquial, Mexican) and its dictionary form. Select several
words to ask about a whole phrase. Everything you mark is saved, and comes back in later lessons until you
mark it as learned.

<img src="docs/screenshots/word.png" width="640" alt="The phrase 'vienen con gimnasio' highlighted, with a popup explaining its meaning, register and usage">

### Lunfardo del día

One or two slang words from the dialogue, with their meaning, where they came from, another example, and
how rude they are, so you know when you can use them.

<img src="docs/screenshots/lunfardo.png" width="720" alt="Lunfardo del día: 'trucho' and 'rajar' with meaning, origin, an example sentence and a note on how informal they are">

### Grammar and questions

A short grammar note about a structure that appeared in that day's conversation, and two comprehension
questions.

<img src="docs/screenshots/grammar-questions.png" width="720" alt="A grammar note about causal 'que', followed by two multiple-choice comprehension questions in Spanish">

### Writing

A small writing task tied to the story, usually replying to one of the characters. It's corrected with
short explanations of each change, and shows how a porteño friend would say the same thing.

<img src="docs/screenshots/writing.png" width="720" alt="A writing task: write a short message to Caro, with hints">

### Your words, and the next lesson

*Mis palabras* lists everything you've marked, with the sentence you found it in, and exports to Anki.
Words you're practising are worked back into new lessons after 1, 2, 4, 7, 14 and 30 days. Each lesson
also adjusts its difficulty: if you marked a lot of words recently, the next one is easier; if you marked
very few, it's a bit harder.

From 7:00 each morning a reminder asks whether you want to open the lesson now, later (it asks again in two
hours) or not today. **Otra charla** writes another lesson whenever you want one.

---

## How it works

```mermaid
flowchart LR
  J["launchd, every 30 min<br/>check.py"] -->|"morning, no lesson yet"| G["core.generate()"]
  G -->|"prompt: story so far, words due for review,<br/>difficulty, what's been taught"| C["claude -p<br/>(no tools)"]
  C -->|"lesson as JSON"| G
  G -->|"each line"| T["tts/speak.py<br/>(Kokoro, local)"]
  T -->|"one WAV per line"| D[("data/<br/>SQLite + lessons + audio")]
  G --> D
  J -->|"reminder dialog"| U(("you"))
  U -->|"browser"| S["server.py<br/>localhost:8642"]
  S --> D
  S -->|"explain a word, check writing"| C
```

- **Lessons are structured data.** Claude returns one JSON object per lesson: the lines (with neutral
  rewrites and translations), a glossary with register labels, the lunfardo of the day, a grammar note,
  questions, a writing task and an updated story summary. The app records which slang and grammar topics
  have been taught, so the next lesson picks new ones. Parsing tolerates code fences and stray text, and
  generation retries once.
- **Spaced review from your clicks.** A marked word is due again after 1, 2, 4, 7, 14 and then 30 days,
  and is worked into a new scene each time, until you mark it learned.
- **Adaptive difficulty.** The share of words you marked in recent lessons is passed into the next prompt,
  aiming for 5–10% new words.
- **A continuing story.** Each lesson rewrites a short running summary (at most 120 words), which keeps the
  characters and plot consistent without sending old lessons back to Claude.
- **Small and local.** The app uses only the Python standard library and a single HTML page. Your words,
  progress, lessons and audio are in `data/` (SQLite and JSON) on your Mac. Only the lesson requests go to
  Claude.
- **Claude runs with no tools** (`--tools ""`): it can only return text, and can't read or change your files.
- **Audio is made with the lesson**, before it appears, so it's ready when you open it. Any line without
  audio falls back to the browser's voice.

| File | What it does |
|---|---|
| `app/core.py` | Settings, database, the lesson prompt, calling Claude, review spacing, difficulty, audio |
| `app/server.py` | The local web server: the lesson, marking words, explanations, writing feedback, audio files |
| `app/check.py` | The half-hourly background check: writes the morning lesson and shows the reminder |
| `app/static/index.html` | The whole page, in one file |
| `tts/speak.py` | Turns lines into audio with Kokoro |
| `setup.sh`, `install.sh`, `uninstall.sh` | Setup, and turning the background jobs on and off |

---

## Set it up on your own computer

### What you need

- A **Mac**. The reminders, background jobs and fallback voices are macOS features.
- **Python 3.10 or newer** (`python3 --version`).
- **[Claude Code](https://docs.claude.com/en/docs/claude-code)**, logged in (see below).
- For the default voice: **[Homebrew](https://brew.sh)** and about 1.5 GB of disk space.
  [uv](https://docs.astral.sh/uv/) is used if you have it.

### Install

```sh
git clone https://github.com/laurenball/spanish-lessons.git
cd spanish-lessons
cp config.example.json config.json    # optional: reminder times, voice, models
./setup.sh
```

`setup.sh` checks the requirements, installs the voice and starts two background jobs: the lesson page at
**http://localhost:8642**, and the morning check. The first lesson takes a minute or two to write.
`./uninstall.sh` stops the background jobs; your data stays in `data/`.

### Claude: subscription or API key

Every lesson, word explanation and writing check is one request to Claude, made through Claude Code.

- **Recommended: a Claude subscription (Pro or Max).** Run `claude` once and log in with your claude.ai
  account. Requests then count towards your plan's usage, with no extra cost.
- **An Anthropic API key costs money for every request.** Claude Code also works with an
  `ANTHROPIC_API_KEY`, which is billed per use by the Anthropic API, separately from any subscription. A
  lesson every day plus every word you click adds up, so use a key only if you don't have a subscription, and
  watch your usage in the [Anthropic console](https://console.anthropic.com). If you have both, make sure
  `ANTHROPIC_API_KEY` isn't set where the app runs, or Claude Code will use the key instead of your plan.

`lesson_model` (empty means your Claude Code default) and `quick_model` (used for word explanations) are set
in `config.json`. To use a different model provider, replace `ask_claude()` in `app/core.py`, the only place
the app calls a model.

### Voice

Set `"voice"` in `config.json`, then run `./setup.sh` again.

| `voice` | What it is | Setup |
|---|---|---|
| `"kokoro"` (default) | [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), an open-source voice model (Apache 2.0) that runs on your Mac, offline and free. Juli, Mateo and Don Rubén each have their own voice. | Installed by `setup.sh` into `tts/.venv` |
| `"mac"` | Your Mac's built-in voices. Better if you download an *Enhanced* or *Premium* Spanish voice: System Settings → Accessibility → Spoken Content → ⓘ next to System voice. | None |
| `"none"` | No audio for lines. | None |

Each character's voice and speed is in `kokoro_voices` (see Kokoro's
[voice list](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md)). Single words you click always use
the Mac's voice, so they play instantly. To use another engine, replace `tts/speak.py`: it reads
`{"voices", "default", "lines": [{"speaker", "text"}]}` as JSON and writes one WAV file per line.

### Adapting it

To learn another language, or Spanish with different characters, a different city or a different level,
fork the repo and change:

1. `LESSON_SYSTEM` in `app/core.py`: the characters, setting, dialect and level, in plain English.
   `LESSON_SHAPE` is the JSON each lesson returns, if you want different sections.
2. The labels in `app/static/index.html` and the reminder in `app/check.py`.
3. `kokoro_lang` and `kokoro_voices` in `app/core.py` (Kokoro has English, Spanish, French, Hindi, Italian,
   Japanese, Brazilian Portuguese and Mandarin).
4. `port`, the database name, and the background job names (`com.espanol.*`) in `install.sh` and
   `uninstall.sh`, if you want to run it alongside this one.

### Tests

```sh
python3 -m unittest discover -s tests -v
```

The tests cover reading Claude's output, word normalisation, review spacing, the difficulty measure,
settings and the voice switch. They run on every push with GitHub Actions (Python 3.10–3.13).

## Licence

MIT. Kokoro is Apache 2.0.
