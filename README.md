# Spanish lessons

This is a small project I built to help with learning a new language. It gives you a new lesson every day,
using conversation to teach you the language in the context of how it is actually used, as well as key
cultural elements that are important shared context between people who speak the language. You practise
both reading and listening, with the English translation close by to keep you moving through the lesson,
which keeps the cognitive load manageable for everyday use. You can click on any word or highlight any
phrase to see its meaning and any context you need.

The app, *Español del día*, is for learning Spanish, focusing on the Argentinian (Rioplatense) dialect and including Cuban,
Puerto Rican and Mexican Spanish, as well as neutral Spanish.

**How it works, briefly:** each morning a background job on your Mac asks Claude to write the day's
lesson as structured data, built around the words you've marked as unknown and the level you've been
reading at. A local, open-source voice model reads every line aloud, and the lesson opens as a small web
page on your own computer. Your words and progress stay on your Mac. To install it, see
[Install it](#install-it) below; there's more on [how it works](#how-it-works) further down.

I've also built a similar app for a beginner learning **Chinese**, which includes teaching commonly used
phrases from ancient texts that most people know and use in everyday life:
[chinese-lessons](https://github.com/laurenball/chinese-lessons).

There are also two city editions of this app: a [Miami edition](https://github.com/laurenball/spanish-lessons-miami)
for a beginner who has just moved to Miami, with the Spanish of its Cuban, Venezuelan, Colombian and other
communities, and a [New York edition](https://github.com/laurenball/spanish-lessons-nyc) for an intermediate
learner who has just moved to New York, with the Spanish of its Puerto Rican, Dominican, Mexican and other
communities.

For Spanish speakers, there's also [Português do dia](https://github.com/laurenball/portugues-lecciones), for a
beginner learning Brazilian Portuguese as it's spoken in Rio de Janeiro.

---

## Install it

You need a Mac and a Claude subscription (Pro or Max). The lessons are written by Claude through Claude Code,
Anthropic's app for using Claude on your computer, so they run on the subscription you already have, with
nothing extra to pay. Each lesson uses a little of your plan's usage.

It takes about 10 minutes. Step 2 sets up Claude Code; the installer in step 3 does everything else, and asks
before installing anything.

1. Open **Terminal** (⌘ Space, then type *Terminal*).
2. Install Claude Code and log in. Skip this step if you already use Claude Code.
   - Paste this and press Return:

     ```
     curl -fsSL https://claude.ai/install.sh | bash
     ```

   - Then start Claude Code:

     ```
     ~/.local/bin/claude
     ```

     Follow its steps to log in with your Claude account. When you reach the chat prompt, type `/exit` and
     press Return.
3. Install the app. Paste this and press Return:

   ```
   curl -fsSL https://raw.githubusercontent.com/laurenball/spanish-lessons/main/get.sh | bash
   ```

4. Answer the installer's questions. Depending on what's already on your Mac, it may:
   - install Homebrew, the standard tool for installing software on a Mac. It asks for your Mac password, so
     you need to be an administrator on the Mac. The password isn't shown as you type it.
   - offer to download Kokoro (about 1.5 GB), a free, open-source voice model that runs on your Mac. It sounds
     more natural than the Mac's built-in voices, though it still isn't perfect. It's recommended; if you skip
     it, the app uses the Mac's voices, and you can add Kokoro later by running the installer again.
5. Your lesson page opens at **http://localhost:8642**. Bookmark it. The first lesson takes a minute or two
   to write.

From then on, a reminder offers each day's lesson at 7:00, or when you next use your Mac if it was off or asleep. You
can also just open the bookmark.

**Good to know**

- The app is installed in a folder called `spanish-lessons` in your home folder. Your words, progress and lessons
  are kept there, on your Mac.
- To update to the latest version, or to retry if something went wrong, run the line from step 3 again. Your
  progress is kept.
- To uninstall, run `~/spanish-lessons/uninstall.sh`, which stops the reminders and the lesson page. You can then
  delete the folder. The Kokoro voice model is stored separately, in `~/.cache/huggingface`.

---

## A lesson

### The morning reminder

The reminder appears at 7:00 if your Mac is on. If it's off or asleep then, the reminder appears within
half an hour of you starting to use it, at any time until 22:00. It asks whether you want to open the lesson
now, later (it asks again in two hours) or not today. Once you've opened the day's lesson, it stops asking.

If you didn't open the last lesson, no new one is written the next day: the reminder offers that
lesson again, so you never fall behind with a pile of unread lessons.

<img src="docs/screenshots/reminder.png" width="420" alt="The morning reminder: Español del día, ¡Buen día! Ya está lista la charla de hoy: «Hielo, sal gruesa y una conservadora chanta». ¿La leemos? with buttons Hoy no, Más tarde and ¡Vamos!">

### The conversation

Each lesson is a short scene from an ongoing magical-realist story. Inés inherits a crumbling boarding house in
San Telmo, Buenos Aires, where every room keeps its own city and year, and all the years share one kitchen. A
developer wants to knock it down, and room 13 won't open. Behind the doors is the political, economic and
cultural history of Argentina, Cuba and Puerto Rico, and the political history South America shares, from
independence to the dictatorships, Plan Cóndor and exile. Indigenous perspectives run all the way through, along
with a plan, centuries old and still learning, for a new Tawantinsuyu, and the question of who owns, works and
cares for the land.

Inés, an out-of-work journalist, speaks Rioplatense Spanish, with *vos*, *che* and lunfardo (Buenos Aires slang).
Tomás, an archivist from Puebla, speaks neutral Latin American Spanish and now and then a Mexican expression.
Regla, who read aloud to the workers of a Havana cigar factory, speaks Cuban Spanish, and Maelo, a cook and
musician from Santurce, Puerto Rican Spanish. Amaru, who studies khipus,
the knotted cords of the Andes, speaks Andean Peruvian Spanish and Quechua, and Ercilia is a Wichí weaver and community leader from
Salta.

<img src="docs/screenshots/lesson.png" width="720" alt="The top of a lesson: date, title, scene, buttons, and the first two lines of dialogue with an English translation and a marked phrase">

- 🔊 Every line can be played aloud, or the whole conversation at once, with a pause button.
- **English** shows the translation under each line (or tap EN on a single line).
- **Neutral** shows a neutral-Spanish version of every regional line, so you can see *vos querés* and
  *tú quieres* side by side.
- **Resaltar jerga** underlines the slang and regional words in the dialogue.

### Tap a word or select a phrase

Click any word you don't know and it's highlighted and explained in the context of that sentence, with
its register (neutral, Rioplatense, lunfardo, Cuban, Puerto Rican, colloquial, Mexican) and its dictionary form. Select several
words to ask about a whole phrase. Slang is explained in the lesson's
glossary and other words are translated when the lesson is prepared, so clicks are instant; a phrase you select
takes a couple of seconds. Everything you mark is saved, and comes back in later lessons until you
mark it as learned.

<img src="docs/screenshots/word.png" width="640" alt="The phrase 'vienen con gimnasio' highlighted, with a popup explaining its meaning, register and usage">

### Jerga del día

One or two slang words from the dialogue, with their meaning, who says them, where they came from, another example, and
how rude they are, so you know when you can use them.

<img src="docs/screenshots/lunfardo.png" width="720" alt="Lunfardo del día: 'trucho' and 'rajar' with meaning, origin, an example sentence and a note on how informal they are">

### La historia real

The real history behind the scene and what it shows about today, in Spanish with an English translation, and a line saying what the episode
made up.

### Sociología

One idea from a sociologist or social thinker, often Torcuato Di Tella, that helps explain the scene, with a real
objection to it.

### Grammar and questions

A short grammar note about a structure that appeared in that day's conversation, and two comprehension
questions.

<img src="docs/screenshots/grammar-questions.png" width="720" alt="A grammar note about causal 'que', followed by two answered comprehension questions in Spanish">

### Writing

A small writing task tied to the story, usually replying to one of the characters. It's corrected with
short explanations of each change, and shows how a porteño friend would say the same thing.

<img src="docs/screenshots/writing.png" width="720" alt="A short message to Caro, corrected, with how a porteño would say it and an explanation of each change">

### Your words, and the next lesson

*Mis palabras* lists everything you've marked, with the sentence you found it in, and exports to Anki.
Words you're practising are worked back into new lessons after 1, 2, 4, 7, 14 and 30 days.

### The level moves with you

Levels run from A1 to C1. At the end of each lesson you can rate it: 😓 too hard, 👍 just right or
😴 too easy. In the first few weeks your ratings quickly find the right level. After that it moves up slowly,
over months, once your ratings, marked words, answers and writing all show you're ready, and steps back down
if lessons get too hard. The current level is shown next to the date.

**Otra charla** writes another lesson whenever you want one.

---

## How it works

```mermaid
flowchart LR
  J["launchd, every 30 min<br/>check.py"] -->|"morning, no lesson yet"| G["core.generate()"]
  G -->|"prompt: story so far, words due for review,<br/>difficulty, what's been taught"| C["claude -p<br/>(no tools)"]
  C -->|"lesson as JSON"| G
  G -->|"check the lesson"| K["claude -p<br/>(web search only)"]
  K -->|"corrections"| G
  G -->|"each line"| T["tts/speak.py<br/>(Kokoro, local)"]
  T -->|"one WAV per line"| D[("data/<br/>SQLite + lessons + audio")]
  G --> D
  J -->|"reminder dialog"| U(("you"))
  U -->|"browser"| S["server.py<br/>localhost:8642"]
  S --> D
  S -->|"explain a word, check writing"| C
```

- **Every lesson is checked before you see it.** A second Claude call, with web search, looks for invented
  slang, English idioms translated word for word, wrong meanings, shaky etymologies and wrong historical facts, and the lesson is
  corrected. What it changed is kept under `corrections` in the lesson's JSON file. If the check can't run,
  the page says so. It catches a lot, but it isn't a native speaker: it can still miss things.
- **Lessons are structured data.** Claude returns one JSON object per lesson: the lines (with neutral
  rewrites and translations), a glossary with register labels, the slang of the day, the real history, a grammar note,
  questions, a writing task and an updated story summary. The app records which slang, history, sociology and grammar topics
  have been taught, so the next lesson picks new ones. Parsing tolerates code fences and stray text, and
  generation retries once.
- **Spaced review from your clicks.** A marked word is due again after 1, 2, 4, 7, 14 and then 30 days,
  and is worked into a new scene each time, until you mark it learned.
- **A level that moves.** `LEVELS` in `app/core.py` is the ladder and `update_level()` the rules for
  moving along it; the last rating and the share of words marked recently also fine-tune each lesson.
- **A continuing story.** Each lesson rewrites a short running summary (at most 180 words), which keeps the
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
| `get.sh` | The one-line install: downloads or updates the app, then runs `setup.sh` |
| `setup.sh`, `install.sh`, `uninstall.sh` | Setup, and turning the background jobs on and off |

---

## More details

### Claude

Lessons are written by Claude through Claude Code, using your Claude subscription (Pro or Max): run
`claude` once and log in. Each lesson, explanation and writing check counts towards your plan's usage, with
no extra cost. Claude Code can also run on an API key, but that's billed for every request, so it isn't
recommended for daily use.

`lesson_model` (empty means your Claude Code default) and `quick_model` (used for word explanations) are set
in `config.json`. To use a different model provider, replace `ask_claude()` in `app/core.py`, the only place
the app calls a model.

### Voice

Set `"voice"` in `config.json`, then run `./setup.sh` again.

| `voice` | What it is | Setup |
|---|---|---|
| `"kokoro"` (default) | [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), an open-source voice model (Apache 2.0) that runs on your Mac, offline and free. The main characters differ in voice or speed. | Installed by `setup.sh` into `tts/.venv` |
| `"mac"` | Your Mac's built-in voices. Better if you download an *Enhanced* or *Premium* Spanish voice: System Settings → Accessibility → Spoken Content → ⓘ next to System voice. | None |
| `"none"` | No audio for lines. | None |

Each character's voice and speed is in `kokoro_voices` (see Kokoro's
[voice list](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md)). Single words you click always use
the Mac's voice, so they play instantly. To use another engine, replace `tts/speak.py`: it reads
`{"voices", "default", "lines": [{"speaker", "text"}]}` as JSON and writes one WAV file per line.

### Adapting it

To learn another language, or Spanish with different characters, a different city or a different level,
fork the repo and change:

1. `LESSON_SYSTEM` in `app/core.py`: the characters, setting and dialect, in plain English, and `LEVELS` for
   the level ladder.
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
