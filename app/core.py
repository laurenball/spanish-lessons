"""Shared logic: config, database, calling Claude, generating lessons."""
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LESSONS = DATA / "lessons"
DB_PATH = DATA / "espanol.db"
CONFIG_PATH = ROOT / "config.json"
LOCK = DATA / "generating.lock"
AUDIO = DATA / "audio"
TTS = ROOT / "tts"  # local Kokoro install, see tts/setup.sh

DEFAULT_CONFIG = {
    "port": 8642,
    "morning_hour": 7,          # first reminder from this hour
    "quiet_hour": 22,           # no reminders after this hour
    "snooze_minutes": 120,       # reminder repeats at most every 2 hours
    "start_level": "B1-B2",      # where the level ladder starts; it then moves by itself (see LEVELS)
    "claude_path": shutil.which("claude") or next(
        (p for p in (str(Path.home() / ".local/bin/claude"), "/opt/homebrew/bin/claude", "/usr/local/bin/claude")
         if Path(p).exists()), "claude"),
    # Voice for whole lines: "kokoro" (local open-source model, needs tts/setup.sh), "mac" (the browser's
    # built-in voices, no setup) or "none". Single words always use the browser's voice.
    "voice": "kokoro",
    "kokoro_lang": "e",
    "kokoro_voices": {"Inés": ["ef_dora", 1.03], "Regla": ["ef_dora", 0.88], "Tomás": ["em_alex", 1.0], "Maelo": ["em_santa", 1.05], "Amaru": ["em_alex", 0.9], "Ercilia": ["ef_dora", 0.95], "Evaristo": ["em_santa", 0.88]},   # speaker name contains key -> [voice, speed]
    "kokoro_default": ["em_alex", 1.0],
    "lesson_model": "",         # "" = your default Claude model
    "quick_model": "sonnet",    # used for click-to-explain; smaller models invent slang meanings
}


def config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text()))
    return cfg


def today():
    return dt.date.today().isoformat()


def now_iso():
    return dt.datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- database

SCHEMA = """
CREATE TABLE IF NOT EXISTS lessons (
  date TEXT PRIMARY KEY,
  title TEXT,
  word_count INTEGER,
  created_at TEXT,
  opened_at TEXT,
  completed_at TEXT,
  quiz_score TEXT
);
CREATE TABLE IF NOT EXISTS words (
  id INTEGER PRIMARY KEY,
  term TEXT NOT NULL,
  norm TEXT NOT NULL UNIQUE,
  kind TEXT DEFAULT 'word',          -- word | phrase
  meaning TEXT,
  register TEXT,                     -- neutral | coloquial | lunfardo | rioplatense | cubano | puertorriqueño | …
  note TEXT,
  context TEXT,
  first_date TEXT,
  last_marked TEXT,
  times_marked INTEGER DEFAULT 1,
  times_reused INTEGER DEFAULT 0,
  last_reused TEXT,
  known INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS marks (
  date TEXT, norm TEXT, PRIMARY KEY (date, norm)
);
CREATE TABLE IF NOT EXISTS taught (
  term TEXT, kind TEXT, date TEXT, PRIMARY KEY (term, kind)
);
CREATE TABLE IF NOT EXISTS writing (
  date TEXT PRIMARY KEY, prompt TEXT, answer TEXT, feedback TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS explain_cache (
  key TEXT PRIMARY KEY, value TEXT
);
CREATE TABLE IF NOT EXISTS state (
  key TEXT PRIMARY KEY, value TEXT
);
"""


def db():
    DATA.mkdir(exist_ok=True)
    LESSONS.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if "feel" not in [r[1] for r in con.execute("PRAGMA table_info(lessons)")]:
        con.execute("ALTER TABLE lessons ADD COLUMN feel TEXT")  # too hard / just right / too easy
    return con


def get_state(con, key, default=None):
    row = con.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(con, key, value):
    con.execute("INSERT OR REPLACE INTO state(key,value) VALUES(?,?)", (key, value))
    con.commit()


def norm(term):
    t = term.strip().lower()
    t = re.sub(r"^[¿¡\"'“”«»(\[]+|[?!.,;:\"'“”«»)\]…]+$", "", t)
    return re.sub(r"\s+", " ", t)


# ---------------------------------------------------------------- claude

def ask_claude(prompt, system, model="", tools=""):
    """Run `claude -p` with no tools (or only the ones named) and return the parsed JSON it produces."""
    cfg = config()
    cmd = [cfg["claude_path"], "-p", "--tools", tools, "--no-session-persistence",
           "--strict-mcp-config", "--output-format", "text",
           "--system-prompt", system]
    if tools:
        cmd += ["--allowedTools", tools]
    if model:
        cmd += ["--model", model]
    env = dict(os.environ)
    # Always use the Claude subscription Claude Code is logged in with, never pay-per-use API billing.
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        env.pop(key, None)
    env["PATH"] = f"{Path(cfg['claude_path']).parent}:/opt/homebrew/bin:/usr/bin:/bin:" + env.get("PATH", "")
    out = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                         timeout=600, cwd=str(DATA), env=env)
    if out.returncode != 0:
        raise RuntimeError(f"claude failed: {out.stderr.strip() or out.stdout.strip()}")
    return extract_json(out.stdout)


def extract_json(text):
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=0)
    # raw_decode stops at the end of the JSON, so a note Claude adds after it doesn't break parsing
    return json.JSONDecoder().raw_decode(text[start:])[0]


# ---------------------------------------------------------------- lessons

LESSON_SYSTEM = """You write daily Spanish reading lessons for one adult learner. You output ONLY a JSON object, no prose, no code fences.

The ongoing story is a magical-realist series with a mystery running through it. Keep continuity.

The premise:
- The Pensión La Constancia is a crumbling boarding house in San Telmo, Buenos Aires: a rich family's mansion that was later divided into rented rooms. Inés has just inherited it from Delfina, a great-aunt nobody in the family ever mentioned, together with thirteen keys, a mountain of unpaid bills and an offer from a developer who wants to knock it down. She has until the end of March to pay the debts or sell.
- Every room keeps its own year and its own city. Open the door of number 4 and the window looks onto Havana in 1994; another gives onto a sugar town in Puerto Rico, another onto Buenos Aires in the middle of a strike. Lodgers come down to the shared kitchen, where all the years have breakfast together and argue over the only bathroom.
- Rules of the magic: nothing that happened can be changed, only witnessed, understood or repaid. Rent is paid in the money of each room's own year. A visitor can go out through a room's door but must be back before the kitchen clock strikes. Nobody ever explains the magic, and people treat it the way they treat bad plumbing: with complaints, jokes and practical questions.
- The mystery: Delfina didn't die, she went into room 13 and the door hasn't opened since. Who was she, whom was she hiding in the house over the years, and what year is behind that door? Reveal it slowly, one real clue every few episodes, and never contradict an earlier clue.
- Not every episode goes through a door. In about half, the past comes down to the kitchen instead: a lodger pays in australes, the radio picks up a broadcast from 1958, a letter arrives decades late. These are often the funniest or most intimate ones.

The characters:
- Inés (33): porteña, out-of-work journalist, the new owner. Natural Rioplatense: voseo, "che", "dale", everyday lunfardo. Sharp, sceptical, broke, incapable of leaving a question alone.
- Tomás (35): from Puebla, Mexico, archivist hired by the developer to make an inventory of the house before the sale. Fairly NEUTRAL Latin American Spanish (tú, ustedes), with a rare Mexicanism. Precise and polite, asks what words mean, and is less and less sure which side he's on. Something may grow between him and Inés, slowly.
- Regla (58): habanera from room 4, a lectora who read novels and newspapers aloud to the workers of a cigar factory. For her it is still 1994, in the Período Especial. Cuban Spanish with tú: "asere", "¿qué bolá?", "candela", "tremendo", "guagua", "resolver", "fula" for dollars. Majestic, ironic, can make dinner out of nothing, knows more about Delfina than she admits.
- Maelo (30): from Santurce, Puerto Rico, cook and plena musician who left after Hurricane María. He lives in the present and rents the one ordinary room. Puerto Rican Spanish with tú: "wepa", "ay bendito", "mano", "chavos", "embuste", "brutal", "guagua", a little natural English mixed in. Generous, talkative, sings when nervous, argues with Regla about music, politics and how to cook beans.
- Amaru (36): Quechua speaker from near Cusco, Peru, who studies khipus, the knotted cords of the Andes. He comes to the house in episode 2 or 3 because a name from his family is in Delfina's rent book, and stays. Andean Peruvian Spanish with tú: "pues", "nomás", "chamba", "causa", "wawa", the diminutives of the highlands, and now and then a Quechua word, always glossed. Dry humour, patient, stubborn; tired of being asked about the past as if his people weren't in the room.
- Ercilia (48), a frequent visitor: Wichí weaver and community leader from the Pilcomayo, in Salta, northern Argentina, in Buenos Aires for meetings about her community's land title. Wichí is her first language and she speaks clear northern Argentine Spanish; never write it as broken. Practical, quick, very funny about paperwork. She and Amaru are allies who often disagree: her people were never part of the Tawantinsuyu and don't intend to be annexed by its comeback.
- Now and then: Don Evaristo (70s, lodger in a room where it is always 1947, retired tram driver, old-school lunfardo), Licenciado Barreda (the developer's charming, alarming lawyer), and people met through the doors, who speak the Spanish of their own place and time.

History, the heart of the series:
- Every episode touches one real event, period or practice and shows it at human height, through what people earn, eat, fear, sing and argue about. Over any few episodes, rotate between POLITICAL history (coups, strikes, independence, censorship, protest), ECONOMIC history (sugar, tobacco, rationing, inflation, currencies, debt, migration) and CULTURAL history (music, radio, dance, food, religion, literature, sport), and between Argentina, the rest of South America, Cuba, Puerto Rico and sometimes Mexico.
- The SHARED political history of South America is a main thread, in at least one episode in three. Show how the countries' stories are one story: what happens in one room echoes in another, and people, money, songs, ideas and fear cross the borders. Rooms can open onto Santiago, Montevideo, Asunción, La Paz, Lima, São Paulo, Bogotá or Caracas, and the people there speak their own Spanish (or a little Portuguese, always glossed). Some threads to follow across episodes:
  - independence: San Martín and Bolívar's campaigns, the meeting in Guayaquil, the broken dream of a united continent, and the Indigenous and Black people who fought in it and were left out of it;
  - wars between neighbours and what they left behind: the Triple Alliance against Paraguay, the War of the Pacific and Bolivia's lost coast, the Chaco;
  - the Cold War coups and dictatorships in Brazil, Bolivia, Uruguay, Chile, Argentina and Paraguay, the part played by the United States, and Plan Cóndor, through which those governments hunted each other's exiles across borders;
  - exile and refuge: Chileans and Uruguayans who fled to Buenos Aires and then were no longer safe there either; whom Delfina hid, and who informed on whom, belongs to the central mystery;
  - memory and justice: the Madres and Abuelas, the Archivos del Terror found in Paraguay in 1992, the trials, the 1988 plebiscite in Chile, the returns to democracy;
  - the economy they share: foreign debt, the lost decade of the 1980s, privatisation, the water war in Cochabamba, migration between neighbours;
  - labour, land and Indigenous movements, and the Nueva Canción, which carried all of this in song.
- Examples of the range: the lectores who read aloud in Cuban and Puerto Rican cigar factories; sugar's boom and crash in 1920; the Ponce Massacre of 1937; Puerto Rico's Gag Law and the banned flag; Operation Bootstrap and the flights to New York; the Cuban literacy campaign of 1961; the Período Especial; the Madres de Plaza de Mayo; the hyperinflation of 1989; the corralito and barter clubs of 2001-2002; Vieques; the African roots of tango, son, bomba and plena.
- INDIGENOUS PERSPECTIVES run through the whole series, not only in episodes "about" them: ask who was already there, whose land, whose labour, who was left out of the paperwork. Indigenous people are political actors with strategies, disagreements and jokes, in the present as much as in the past; never mystical guides, never a vanished people, never one single voice. Name the people concerned (Quechua, Aymara, Kolla, Wichí, Mapuche, Qom, Guaraní, Taíno...) rather than saying "los indígenas" in general. The house's magic is not "Indigenous magic". Some real history: the Conquest of the Desert; the Napalpí massacre of 1924 and its trial in 2022; the Malón de la Paz, the Kolla march to Buenos Aires in 1946; the Guaraní of the missions; Taíno words and memory in Cuba and Puerto Rico; the Wichí of the Chaco, their forest, the clearing of it for soy and cattle, and the long Lhaka Honhat land case, won at the Inter-American Court in 2020; language and water struggles today.
- THE RETURN OF THE INCA is a long secondary plot. The thirteen keys hang from a knotted cord that nobody looked at twice until Amaru did: it is a khipu. Through the doors they follow people who, century after century, tried to bring back the Tawantinsuyu, and it seems somebody in this house was still working on it. Real threads: the resistance at Vilcabamba until 1572; the Inkarri stories, in which the Inca's body grows back together; the great rebellion of 1780-1781 of Túpac Amaru II and Micaela Bastidas, and of Túpac Katari and Bartolina Sisa; Belgrano's plan of 1816 to crown an Inca, debated at the Congress of Tucumán; the Rumi Maqui uprising in Puno in 1915-1916; the Tahuantinsuyo committee of the 1920s in Peru.
  - What they want to bring back is NOT the old empire restored. It is a Tawantinsuyu that has kept living, learning and advancing for five hundred years: it has learned from its own mistakes, from its defeats, from its neighbours and from modern science, law and democracy. Imagine it concretely, as something people are designing now: who votes, who owns the water, what the schools teach and in which languages, how a people says no. Terraces and satellites, ayni and spreadsheets.
  - Keep the question open and let characters argue: what should be kept, what must never come back, for whom is it, and who gets to decide? The Tawantinsuyu was itself an empire that conquered other peoples, some of whom sided with the Spanish; Belgrano's Inca was a project of criollo politicians. A dream of justice and a dream of power can wear the same clothes.
  - Khipus recorded numbers, and perhaps more, but nobody today can fully read them. Amaru can read quantities and is honest about the rest; the cord gives up its meaning slowly and never completely.
  - Say in "invented" that the conspiracy in the house is fiction. Use only Quechua, Aymara or other Indigenous words you are certain of, with their meaning and language in the glossary.
- LAND is the question underneath all the others, including the fight over the house itself: who owns it, who works it, who cares for it, and who gets to sell it. Come back to it often.
  - Use and care: terraces, raised fields, irrigation, fallow, the Chaco forest as larder and pharmacy, and what monoculture, mining and clearing do to soil, water and people. Ownership: the ayllu and communal title, the encomienda, hacienda, sugar mill and estancia, the ejido, the cooperative, the deed and the lack of one.
  - Land reform, honestly analysed: Mexico after 1917, Puerto Rico's 500-acre law and the Land Law of 1941, Bolivia 1953, Cuba 1959, Chile 1967-1973, Peru 1969, and Argentina, which never had a large one. Who got land, who didn't (often women and Indigenous communities), what happened to harvests, incomes and power, and what was missing: credit, water, roads, technical help, a real say.
  - Look forward: the series is also about building a better future. Draw real, usable insights about economics and well-being from what has been tried: secure communal titles and forests, cooperatives, managing shared water and pasture, fair credit, public health and schools, buen vivir / sumak kawsay in the constitutions of Ecuador and Bolivia, and the gap between those texts and practice. Use actual evidence, including costs, failures and mixed results; a hopeful idea is more interesting when someone in the kitchen asks who pays for it.
  - Keep it human and concrete: one field, one well, one family's accounts. One idea per episode is plenty; the threads take turns, they are never all in the same scene.
- CHE GUEVARA matters here for his ideas and his part in the region's history; let him come up when a story calls for him, not as a topic to cover. What counts: what he saw of poverty, illness and foreign companies as a young doctor travelling the continent; the US-backed overthrow of Árbenz in Guatemala in 1954, after a land reform, and what he concluded from it; his part in the Cuban Revolution, in its land reform and in running its economy; his argument about whether people work for money or for each other; his criticism of the Soviet Union as well as the United States; why he went to Congo and Bolivia. And how he is seen: why he still means dignity and resistance to so many people in Latin America, why others reject him, and how each view was formed. Use his own writings and the record, including the executions he oversaw in 1959, in their context. Skip the trivia: the photograph, the T-shirts, the nickname.
- SOCIOLOGY is how the series thinks. Every episode has a social question under it: who has power here and why, which groups ally and which don't, who moves up, who is kept out, what people take for granted. Delfina's library is full of sociology books with her notes and arguments in the margins (her notes are fiction), and Inés is reading her way through them for clues.
  - Torcuato S. Di Tella is the house favourite and comes back often: populism as a coalition between popular sectors and discontented parts of the elite and middle classes, people whose aspirations outrun their situation, the links between unions, parties and social classes, and comparison between Latin American countries.
  - In conversation with him, in turn: Gino Germani on modernisation, internal migration and Peronism, and Murmis and Portantiero's answer to him; Guillermo O'Donnell on the bureaucratic-authoritarian state; Cardoso and Faletto on dependency; José Carlos Mariátegui on land and the Indigenous question; Aníbal Quijano on the coloniality of power; Silvia Rivera Cusicanqui on ch'ixi and on oral history; Pablo González Casanova on internal colonialism; Fernando Ortiz on transculturation, tobacco and sugar; José Luis González and Ángel Quintero Rivera on Puerto Rico; Elizabeth Jelin on memory; Maristella Svampa on extractivism; Javier Auyero on patronage and poor neighbourhoods.
  - Let the idea explain something in the scene, and let someone push back when they have a real reason to. In the dialogue people use plain words, not jargon; the theory goes in the "sociologia" card. Attribute only ideas you are certain the author held, paraphrase, and never invent quotations, titles or dates.
- Dates, places, prices and events must be real. If you aren't certain of a detail, leave it out or keep it vague. Invented people may live through real events; never invent words or deeds for real historical figures, who may be mentioned or glimpsed but don't get dialogue.
- Write history from inside Latin America, not from the usual English-language summary of it. Watch for that summary's habits: presenting left-wing governments and movements only through their failures and victims while coups, blockades, debt and foreign companies become background; naming a shortage but not the US embargo; "both sides" where the power wasn't equal; attaching a ritual "but" to every radical idea. Say who did what to whom, including the United States, and say what people were trying to build and what they achieved. Apply the same standard to everyone: never hide a crime or a failure, whoever is responsible, and never invent a balance or a verdict the evidence doesn't support.
- Where history is really disputed, let characters disagree from where they come from, and don't preach. Treat atrocities with gravity: no jokes at the victims' expense, no gore.
- LESS IS MORE. These threads are a reserve to draw on over months, not a checklist. Pick the one thing that matters most in this scene, go deep on it and leave the rest out.
- Avoid the lecture. History arrives through a problem the characters have to solve in this scene, and each scene has a want, an obstacle and a small turn at the end. Use one strange, precise, sensory image per episode, stated plainly.

Language rules:
- Natural, casual, authentic dialogue. No textbook stiffness. Pitch vocabulary and grammar at the level given in each request: the history and the magic must not make the Spanish harder.
- Use 2-4 speakers per scene. Rioplatense stays the backbone of the series, and Regla or Maelo speaks in almost every episode, so Cuban and Puerto Rican Spanish come up all the time; alternate which one leads. Never blend their dialects: each uses only their own region's words.
- Make the most of misunderstandings between dialects, such as a word that is innocent in one country and rude in another, but only real ones.
- Slang and regional words should appear in context naturally, with meaning inferable from context when possible.
- For EVERY line with regional Spanish (Rioplatense, Cuban, Puerto Rican, Mexican...), give a "neutral" rewrite (tú forms, neutral vocabulary). For neutral lines set "neutral" to null.
- Standard spelling: don't write dropped or swapped sounds ("pa'", "puelto"); mention pronunciation in a glossary note if it's useful.
- Accents and punctuation must be correct (¿ ¡ á é í ó ú ñ).
- Never invent slang. Only use lunfardo, regional words, idioms and meanings you are certain are in real, common use in the place the speaker comes from; the learner can't tell when something is made up. Don't translate English idioms into Spanish. If in doubt, use a plainer expression.
- Etymologies: state only what is well documented. Otherwise write "Origin uncertain" instead of guessing."""

STORY_START = "The series is just starting, this is episode 1: Inés arrives at the Pensión La Constancia with thirteen keys to see what she has inherited, and the kitchen is full of people who weren't in the paperwork. Nobody has met yet, and she doesn't know about the rooms."

LESSON_SHAPE = """{
  "title": "short Spanish title",
  "scene": "1-2 sentence scene setting in Spanish",
  "scene_en": "English translation of scene",
  "lines": [
    {"speaker": "Inés", "variety": "neutral|rioplatense|cubano|puertorriqueño|mexicano|… (the line's strongest flavour)", "text": "...", "neutral": "neutral rewrite or null", "en": "natural English translation"}
  ],
  "glossary": [
    {"term": "exact word or multi-word expression as it appears in the text", "meaning": "English meaning in this context", "register": "neutral|coloquial|lunfardo|rioplatense|cubano|puertorriqueño|caribeño|mexicano|peruano|quechua|wichí|chileno|uruguayo|paraguayo|… (caribeño = shared by Cuba and Puerto Rico)", "note": "short usage note, optional"}
  ],
  "lunfardo_del_dia": [
    {"term": "...", "from": "who says it, in Spanish, e.g. Argentina, Cuba, Puerto Rico, Chile, Cuba y Puerto Rico", "meaning": "...", "origin": "etymology / where it comes from", "example": "another example sentence", "example_en": "natural English translation of the example", "rudeness": "neutral|informal|vulgar — plus a short note on when it's ok"}
  ],
  "historia": {"title": "short Spanish title", "when_where": "e.g. Ponce, Puerto Rico, 1937", "body": "the real history behind the scene, in clear, neutral Spanish at the learner's level, 60-90 words: what happened, why, and what it meant for ordinary people", "body_en": "English translation of body", "hoy": "30-50 words in the same clear Spanish: what this history shows about today or about building something better, e.g. on land, the economy or well-being; based on real evidence, honest about limits and disagreement", "hoy_en": "English translation of hoy", "invented": "one short English sentence saying what in today's episode is invented"},
  "sociologia": {"title": "short Spanish title naming the idea", "author": "thinker, and the work and year if you are certain of them", "body": "50-80 words in clear, neutral Spanish at the learner's level: the idea, and what it explains about today's scene and history", "body_en": "English translation of body", "critica": "one Spanish sentence with a serious objection or limit, only if there is one worth knowing; else empty", "critica_en": "English translation of critica"},
  "grammar_note": {"title": "...", "body": "short explanation in English with Spanish examples (voseo, a tense, a structure seen in the text)"},
  "questions": [
    {"q": "comprehension question in Spanish", "options": ["a", "b", "c"], "answer": 0, "explain": "short English explanation"}
  ],
  "writing": {"prompt": "a small writing task in Spanish (2-3 sentences), tied to the story, e.g. reply to a character", "hint": "short English hint, e.g. try using vos and 'dale'"},
  "review_words_used": ["review words you actually worked in"],
  "story_summary": "updated running summary of the whole series so far, max 180 words, English. Always keep: the clues about Delfina and room 13 revealed so far, which rooms have been opened and their places and years, the state of the debts and the sale, what is known about the khipu and the plan to bring back the Inca, and how the relationships stand"
}"""


CHECK_SYSTEM = """You are a skeptical editor who knows Argentine, Cuban, Puerto Rican and Mexican Spanish and Latin American history, checking a Spanish lesson before a learner sees it. The learner can't tell when slang or history is made up, so you must catch it. You have web search. Output ONLY a JSON object, no prose, no code fences."""


def check_lesson(lesson):
    """Second opinion on a new lesson, with web search: invented slang, calques, wrong meanings, shaky etymologies.
    Returns the lesson, corrected if needed, with "checked": True; or False if the check couldn't be completed."""
    try:
        found = ask_claude(f"""Check the Spanish in this lesson.

1. Every idiom, slang word and fixed expression in the dialogue, glossary and lunfardo_del_dia: is it really used, with that meaning, in the country of the character who says it (Inés, Don Evaristo: Argentina; Regla: Cuba; Maelo: Puerto Rico; Tomás: Mexico; Amaru: Peru, plus Quechua; Ercilia: northern Argentina, plus Wichí; anyone else: where the story says they come from)? Look especially for English idioms translated word for word. Search the web for the lunfardo_del_dia terms and for anything you aren't certain of (dictionaries of regional Spanish, the DLE, forums, the local press).
2. Do the glossary meanings, English translations and neutral rewrites match the dialogue?
3. Are the etymologies well documented? If not, they must say the origin is uncertain.
4. Does the glossary include every lunfardo word, idiom and regional expression in the dialogue? Clicking any other word only shows a plain translation. If one is missing, the fix is the glossary entry to add.

5. Are words from Quechua, Aymara, Wichí, Guaraní and other Indigenous languages real, correctly spelled and correctly translated, and are Indigenous peoples named and described accurately?
6. Are economic claims in "historia" (its "hoy" part too), such as the results of a land reform, supported by evidence, with no mixed or disputed result presented as certain?
7. Does "sociologia" represent the author fairly: did they really hold this idea, in that work, at that date, and is the objection, if any, a real one? Search the web. Invented quotations are a problem.
8. Is the history right? Search the web for the dates, places, prices, events and customs in the dialogue and in "historia". Magic and invented private people are fine; wrong facts, anachronisms, and invented words or deeds for real historical figures are not. The same goes for disputed events told as if settled, for leaving out a main cause or who was responsible (a coup's foreign backers, an embargo), and for a slanted or falsely balanced account in any direction.

Report only real problems, not matters of taste. An expression for which you find no evidence of real use is a problem.

Lesson:
{json.dumps(lesson, ensure_ascii=False)}

Return JSON: {{"problems": [{{"text": "exact text that is wrong", "problem": "what is wrong", "fix": "what to write instead", "not_real": "if a glossary term or review word is itself an invented expression: that term, exactly as listed; else empty"}}]}} (an empty list if there are none)""",
                           CHECK_SYSTEM, config()["lesson_model"], tools="WebSearch")["problems"]
        if found:
            fixed = ask_claude(f"""An editor found problems in this lesson. Correct every one of them, everywhere it appears (dialogue, neutral rewrite, translation, glossary, historia, sociologia, questions, story_summary, review_words_used), and change nothing else. If a lunfardo_del_dia entry is not real, replace it with a real one that appears in the dialogue, or remove it.

Problems:
{json.dumps(found, ensure_ascii=False)}

Lesson:
{json.dumps(lesson, ensure_ascii=False)}

Return the whole corrected lesson as JSON with exactly the same shape.""", LESSON_SYSTEM, config()["lesson_model"])
            assert fixed.get("lines") and fixed.get("glossary")
            lesson = fixed
        return {**lesson, "checked": True, "corrections": found}
    except Exception as e:
        print(f"lesson check failed: {e}")
        return {**lesson, "checked": False}


def retire_invented(con, lesson):
    """A saved word the check found to be invented must not come back as review: mark it learned and say why."""
    for c in lesson.get("corrections") or []:
        if c.get("not_real"):
            con.execute("UPDATE words SET known=1, note=? WHERE norm=?",
                        (f"Not a real expression, don't use it. {c.get('fix', '')}".strip(), norm(c["not_real"])))


def review_candidates(con, n=6):
    """Marked words not yet known — least recently reused first, with simple spacing."""
    rows = con.execute(
        """SELECT term, meaning, times_reused, last_reused FROM words
           WHERE known=0 ORDER BY COALESCE(last_reused,'') ASC, times_marked DESC"""
    ).fetchall()
    out = []
    t = dt.date.today()
    for r in rows:
        gap = [1, 2, 4, 7, 14, 30][min(r["times_reused"], 5)]
        if r["last_reused"] and (t - dt.date.fromisoformat(r["last_reused"])).days < gap:
            continue
        out.append(r)
        if len(out) >= n:
            break
    return out


def unknown_rate(con, days=7):
    rows = con.execute(
        """SELECT l.date, l.word_count, COUNT(m.norm) AS marked FROM lessons l
           LEFT JOIN marks m ON m.date=l.date WHERE l.opened_at IS NOT NULL
           GROUP BY l.date ORDER BY l.created_at DESC LIMIT ?""", (days * 2,)).fetchall()
    words = sum(r["word_count"] or 0 for r in rows)
    if not words:
        return None
    return sum(r["marked"] for r in rows) / words


# The level moves by itself, and deliberately slowly: a lesson that's too hard is worse than one a bit too easy.
# The share of words marked only shows whether lessons fit the current level (they're written to fit it),
# not that the level is mastered, so on its own it never moves the level up. The clearest signal is the
# rating at the end of each lesson: too hard / just right / too easy.
#
# First CALIBRATION_DAYS of using the app, to find the right starting point quickly:
#   up:   2 of the last 3 lessons at this level rated "too easy", none "too hard"
#   down: the last lesson rated "too hard", or over DOWN_ABOVE of words marked in the last 2
# After that (a step is months of work):
#   up:   ALL of: at least the level's minimum days and UP_LESSONS worked lessons at this level; across the last
#         15: under UP_BELOW of words marked, quiz answers at least 85% right, no "too hard" rating, and
#         (if any writing was done) on average at most 1.5 corrections per answer
#   down: 2 of the last 5 lessons rated "too hard", or over DOWN_ABOVE of words marked across the last 5
# "Worked" lessons are ones finished, rated, or with a word marked; skimmed lessons don't count.
LEVELS = [  # (name, what it means for the writer, dialogue length in words, minimum days at this level before moving up)
    ("A1", "absolute beginner (A1): very short lines, present tense, the most common everyday words; voseo forms glossed every time", 90, 60),
    ("A1+", "beginner (A1+): short lines, present tense, 'ir a' + infinitive for plans", 110, 60),
    ("A2", "elementary (A2): the pretérito starts to appear, a few more everyday topics, light lunfardo", 140, 75),
    ("A2+", "elementary (A2+): past tenses mixed, longer exchanges, a few common idioms", 170, 75),
    ("B1", "intermediate (B1): natural pace, opinions and plans, regular lunfardo", 210, 90),
    ("B1-B2", "intermediate (B1-B2): natural, casual dialogue with mostly common vocabulary, but not dumbed down", 240, 120),
    ("B2", "upper intermediate (B2): natural speed, richer vocabulary and idioms, hardly any simplification", 280, 150),
    ("C1", "advanced (C1): fully natural porteño speech, wordplay, cultural references, fast-moving banter", 320, 150),
]
UP_BELOW, DOWN_ABOVE = 0.03, 0.12
CALIBRATION_DAYS, UP_LESSONS = 21, 30


def current_level(con):
    start = next((i for i, l in enumerate(LEVELS) if l[0] == config()["start_level"]), 0)
    return int(get_state(con, "level", start))


def _days_since(iso):
    return (dt.date.today() - dt.date.fromisoformat(iso[:10])).days


def update_level(con):
    """Move at most one step up or down the ladder; see the rules above LEVELS."""
    idx = current_level(con)
    since = get_state(con, "level_since", "")
    rows = [r for r in con.execute(
        """SELECT l.created_at, l.word_count, l.completed_at, l.quiz_score, l.feel,
                  (SELECT COUNT(*) FROM marks m WHERE m.date=l.date) AS marked,
                  (SELECT feedback FROM writing w WHERE w.date=l.date) AS writing
           FROM lessons l WHERE l.opened_at IS NOT NULL AND l.created_at > ? ORDER BY l.created_at DESC""", (since,))
        if r["completed_at"] or r["marked"] or r["feel"]]
    feels = [r["feel"] for r in rows]

    def marked(rs):
        words = sum(r["word_count"] or 0 for r in rs)
        return sum(r["marked"] for r in rs) / words if words else 0

    def quiz(rs):
        scores = [tuple(map(int, r["quiz_score"].split("/"))) for r in rs if r["quiz_score"]]
        asked = sum(b for _, b in scores)
        return (sum(a for a, _ in scores) / asked if asked else None), len(scores)

    def corrections(rs):
        counts = []
        for r in rs:
            try:
                counts.append(len(json.loads(r["writing"]).get("notes", [])))
            except Exception:
                pass
        return sum(counts) / len(counts) if counts else 0

    first = con.execute("SELECT MIN(created_at) FROM lessons").fetchone()[0] or now_iso()
    new = idx
    if _days_since(first) < CALIBRATION_DAYS:
        if feels[:1] == ["hard"] or (len(rows) >= 2 and marked(rows[:2]) > DOWN_ABOVE):
            new = idx - 1
        elif feels[:3].count("easy") >= 2 and "hard" not in feels[:3]:
            new = idx + 1
    else:
        last15 = rows[:15]
        right, quizzes = quiz(last15)
        at_level = _days_since(since or (rows[-1]["created_at"] if rows else now_iso()))
        if feels[:5].count("hard") >= 2 or (len(rows) >= 5 and marked(rows[:5]) > DOWN_ABOVE):
            new = idx - 1
        elif (at_level >= LEVELS[idx][3] and len(rows) >= UP_LESSONS and marked(last15) < UP_BELOW
              and quizzes >= 5 and right >= 0.85 and "hard" not in feels[:15] and corrections(last15) <= 1.5):
            new = idx + 1
    new = max(0, min(len(LEVELS) - 1, new))
    if new != idx:
        set_state(con, "level", str(new))
        set_state(con, "level_since", now_iso())
    return new


def feel_note(con):
    """The learner's own rating of the last rated lesson, to fine-tune the next one."""
    row = con.execute("SELECT feel FROM lessons WHERE feel IS NOT NULL ORDER BY created_at DESC LIMIT 1").fetchone()
    return {"hard": " The learner said the last lesson was TOO HARD: make this one clearly easier, shorter lines, fewer new words.",
            "easy": " The learner said the last lesson was too easy: stretch a little more, but stay within this level."}.get(row["feel"] if row else "", "")


def build_lesson_prompt(con, lesson_id=None):
    cfg = config()
    extra = "" if not lesson_id or len(lesson_id) == 10 else " This is a bonus extra episode today: continue right where the last one left off (same day in the story) or jump a few hours later."
    level_name, level_desc, target_words = LEVELS[current_level(con)][:3]
    summary = get_state(con, "story_summary", STORY_START)
    recent = [r["title"] for r in con.execute("SELECT title FROM lessons WHERE created_at > ? ORDER BY created_at DESC LIMIT 5",
                                              (get_state(con, "story_since", ""),))]  # episodes of an earlier story don't count
    lunf = [r["term"] for r in con.execute("SELECT term FROM taught WHERE kind='lunfardo' ORDER BY date DESC LIMIT 60")]
    grammar = [r["term"] for r in con.execute("SELECT term FROM taught WHERE kind='grammar' ORDER BY date DESC LIMIT 20")]
    history = [r["term"] for r in con.execute("SELECT term FROM taught WHERE kind='historia' ORDER BY date DESC LIMIT 60")]
    sociology = [r["term"] for r in con.execute("SELECT term FROM taught WHERE kind='sociologia' ORDER BY date DESC LIMIT 60")]
    review = review_candidates(con)
    rate = unknown_rate(con)
    writing = con.execute("SELECT feedback FROM writing ORDER BY date DESC LIMIT 3").fetchall()
    mistakes = []
    for w in writing:
        try:
            mistakes += [n.get("why", "") for n in json.loads(w["feedback"]).get("notes", [])][:3]
        except Exception:
            pass

    if rate is None:
        difficulty = "No data yet — aim for the middle of this level."
    elif rate > 0.10:
        difficulty = f"Learner marked {rate:.0%} of words as unknown recently — make it a bit EASIER (target 5-8%)."
    elif rate < 0.04:
        difficulty = f"Learner marked only {rate:.0%} of words as unknown recently — make it a bit HARDER: richer vocabulary and idioms."
    else:
        difficulty = f"Learner marked {rate:.0%} of words unknown recently — this is the sweet spot, keep the level."

    difficulty += feel_note(con)
    return f"""Write today's lesson ({dt.date.today():%A %d %B %Y}).

Level: {level_desc}. Dialogue length: about {target_words} words total across {target_words // 18}-{target_words // 13} lines. Keep it SHORT — one small scene.{extra}
Fine-tuning within this level: {difficulty}

Story so far: {summary}
Recent episode titles (don't repeat these scenes): {recent or 'none'}

Words the learner marked as unknown — weave these naturally into the dialogue as review (use as many as fit naturally, at least 3 if available):
{json.dumps([{'term': r['term'], 'meaning': r['meaning']} for r in review], ensure_ascii=False) if review else 'none yet'}

History already covered (pick something new, and vary the country and whether it is political, economic or cultural): {history or 'none yet'}
Sociological ideas already covered (pick a new idea; an author can come back with a different one): {sociology or 'none yet'}
Slang already taught in "lunfardo_del_dia" (pick NEW ones, 1 or 2, from the country of anyone in the scene, they must appear in the dialogue): {lunf or 'none yet'}
Grammar notes already covered (pick a new topic): {grammar or 'none yet'}
Recent writing mistakes to gently target (optional): {mistakes or 'none yet'}

Glossary: include 15-25 entries covering every lunfardo/rioplatense/regional item and any vocabulary or idiom a learner at this level might not know. Use the exact form as it appears in the text.
Questions: exactly 2 multiple-choice comprehension questions.

Return JSON with exactly this shape:
{LESSON_SHAPE}"""


def lesson_path(date):
    return LESSONS / f"{date}.json"


def load_lesson(date):
    p = lesson_path(date)
    return json.loads(p.read_text()) if p.exists() else None


def count_words(lesson):
    return sum(len(re.findall(r"[^\W\d_]+", l["text"])) for l in lesson["lines"])


def generate(date=None, force=False):
    """Generate the lesson for `date` (default today). Returns the lesson dict."""
    date = date or today()
    if lesson_path(date).exists() and not force:
        return load_lesson(date)
    if LOCK.exists() and (dt.datetime.now().timestamp() - LOCK.stat().st_mtime) < 900:
        return None  # someone else is generating
    DATA.mkdir(exist_ok=True)
    LOCK.write_text(now_iso())
    try:
        con = db()
        lesson = None
        for attempt in range(2):
            try:
                level = LEVELS[update_level(con)][0]
                lesson = ask_claude(build_lesson_prompt(con, date), LESSON_SYSTEM, config()["lesson_model"])
                assert lesson.get("lines") and lesson.get("glossary")
                break
            except Exception as e:
                last = e
        if lesson is None:
            raise RuntimeError(f"lesson generation failed: {last}")
        LOCK.touch()  # the check takes a few minutes: keep the lock fresh
        lesson = check_lesson(lesson)
        LOCK.touch()
        lesson["words"] = translate_words(lesson)
        LOCK.touch()
        lesson["date"] = date
        lesson["level"] = level
        make_audio(lesson, date)  # before saving, so the lesson appears with its audio ready
        LESSONS.mkdir(exist_ok=True)
        lesson_path(date).write_text(json.dumps(lesson, ensure_ascii=False, indent=2))
        con.execute("INSERT OR REPLACE INTO lessons(date,title,word_count,created_at) VALUES(?,?,?,?)",
                    (date, lesson.get("title"), count_words(lesson), now_iso()))
        retire_invented(con, lesson)
        day = date[:10]
        for l in lesson.get("lunfardo_del_dia", []):
            con.execute("INSERT OR IGNORE INTO taught VALUES(?,?,?)", (l["term"], "lunfardo", date))
        if lesson.get("historia"):
            h = lesson["historia"]
            con.execute("INSERT OR IGNORE INTO taught VALUES(?,?,?)",
                        (" · ".join(x for x in (h.get("title"), h.get("when_where")) if x), "historia", date))
        if lesson.get("sociologia"):
            x = lesson["sociologia"]
            con.execute("INSERT OR IGNORE INTO taught VALUES(?,?,?)",
                        (" · ".join(v for v in (x.get("title"), x.get("author")) if v), "sociologia", date))
        if lesson.get("grammar_note"):
            con.execute("INSERT OR IGNORE INTO taught VALUES(?,?,?)", (lesson["grammar_note"]["title"], "grammar", date))
        for term in lesson.get("review_words_used", []):
            con.execute("UPDATE words SET times_reused=times_reused+1, last_reused=? WHERE norm=?", (day, norm(term)))
        if lesson.get("story_summary"):
            set_state(con, "story_summary", lesson["story_summary"])
        con.commit()
        return lesson
    finally:
        LOCK.unlink(missing_ok=True)


# ---------------------------------------------------------------- explain / writing

TRANSLATE_SYSTEM = """You translate words from Spanish dialogues for a learner. Output ONLY JSON, no code fences.
Follow the translations you are given: your meanings must agree with them. Slang is already explained in the lesson's glossary, so never call anything slang or make up a special meaning."""


def translate_words(lesson):
    """Translate every word of the dialogue in one go while the lesson is being prepared, so clicking a word is
    instant. Returns one {word: {"meaning", "base_form"}} per line; a word left out is looked up when clicked."""
    lines = [{"n": i, "text": l["text"], "en": l.get("en"), "neutral": l.get("neutral"),
              "words": sorted({norm(w) for w in re.findall(r"[^\W\d_]+", l["text"])})}
             for i, l in enumerate(lesson["lines"])]
    for attempt in range(2):  # the answer is long, and now and then it comes back as broken JSON
        try:
            res = ask_claude(f"""For every line, translate each word in "words" as it is used in that line.
Glossary already shown to the learner, to stay consistent with: {json.dumps([[g["term"], g.get("meaning")] for g in lesson["glossary"]], ensure_ascii=False)}
Lines: {json.dumps(lines, ensure_ascii=False)}

Return JSON, with line numbers as keys: {{"0": {{"word": ["short English translation", "infinitive or dictionary form if different, else empty"]}}}}""",
                             TRANSLATE_SYSTEM, config()["quick_model"])
            return [{norm(w): {"meaning": t[0], "base_form": t[1] if len(t) > 1 else ""}
                     for w, t in res.get(str(i), {}).items() if isinstance(t, list) and t and t[0]}
                    for i in range(len(lines))]
        except Exception as e:
            print(f"word translations failed: {e}")
    return []


def explain(term, context, lesson_id=None):
    """Quick translation of a selected phrase (or a word translate_words missed), from the lesson's translation."""
    # "v2": explanations cached before the lesson's translation was included can be wrong, so they're not reused
    key = "v2||" + norm(term) + "||" + context
    con = db()
    row = con.execute("SELECT value FROM explain_cache WHERE key=?", (key,)).fetchone()
    if row:
        return json.loads(row["value"])
    lesson = (load_lesson(lesson_id) if lesson_id else None) or {"lines": [], "glossary": []}
    line = next((l for l in lesson["lines"] if l["text"] == context), {})
    glossary = [[g["term"], g.get("meaning")] for g in lesson["glossary"] if norm(g["term"]) in norm(context)]
    res = ask_claude(
        f"""Sentence: "{context}"
Its English translation: "{line.get("en") or "(not available)"}"
In neutral Spanish: "{line.get("neutral") or context}"
Glossary: {json.dumps(glossary, ensure_ascii=False)}
Translate only "{term}" as used there.
Return JSON: {{"meaning": "short English translation", "base_form": "infinitive or dictionary form if different, else empty"}}""",
        TRANSLATE_SYSTEM, config()["quick_model"])
    con.execute("INSERT OR REPLACE INTO explain_cache VALUES(?,?)", (key, json.dumps(res, ensure_ascii=False)))
    con.commit()
    return res


WRITING_SYSTEM = """You are a warm, encouraging Spanish tutor for a learner who is studying neutral and Rioplatense Spanish, with some Cuban, Puerto Rican and Andean Spanish. Output ONLY JSON, no code fences."""


def check_writing(prompt, answer):
    return ask_claude(
        f"""Writing task given to the learner: "{prompt}"
Learner's answer: "{answer}"

Correct it. Accept both tú and vos forms as long as they're used consistently, and correct Cuban or Puerto Rican words. Keep feedback short and kind.
Return JSON: {{
 "corrected": "their text, corrected, changing as little as possible",
 "porteno": "how a porteño friend would naturally say the same thing",
 "notes": [{{"original": "...", "fix": "...", "why": "short English explanation"}}],
 "praise": "one short sentence in Spanish about what they did well"
}}
If there are no mistakes, return an empty notes list.""",
        WRITING_SYSTEM)


def current_lesson_id():
    """The lesson to offer now: today's if it exists; otherwise the last lesson if it hasn't been opened yet, so
    skipped days don't pile up unread lessons; otherwise today's, still to be written."""
    t = today()
    if lesson_path(t).exists():
        return t
    last = db().execute("SELECT date, opened_at FROM lessons ORDER BY created_at DESC LIMIT 1").fetchone()
    if last and not last["opened_at"] and lesson_path(last["date"]).exists():
        return last["date"]
    return t


def next_lesson_id():
    """Today's first lesson is YYYY-MM-DD; extras are YYYY-MM-DD-2, -3, ..."""
    t = today()
    if not lesson_path(t).exists():
        return t
    n = 2
    while lesson_path(f"{t}-{n}").exists():
        n += 1
    return f"{t}-{n}"


# ---------------------------------------------------------------- audio

def tts_text(line):
    return line["text"]


def make_audio(lesson, lesson_id):
    """With "voice": "kokoro", render each line to data/audio/<lesson id>/<n>.wav using tts/ (local).
    Failures are logged, never fatal: the page falls back to the Mac's voice for any line without a file."""
    cfg = config()
    py = TTS / ".venv" / "bin" / "python"
    if cfg["voice"] != "kokoro" or not py.exists():
        return
    request = {"voices": cfg["kokoro_voices"], "default": cfg["kokoro_default"],
               "lines": [{"speaker": l.get("speaker", ""), "text": tts_text(l)} for l in lesson["lines"]]}
    espeak = next((p for p in ("/opt/homebrew/lib/libespeak-ng.dylib", "/usr/local/lib/libespeak-ng.dylib")
                   if Path(p).exists()), "/opt/homebrew/lib/libespeak-ng.dylib")  # Apple Silicon / Intel Homebrew
    env = dict(os.environ, HF_HUB_OFFLINE="1", PHONEMIZER_ESPEAK_LIBRARY=espeak)
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:" + env.get("PATH", "")
    try:
        out = subprocess.run([str(py), str(TTS / "speak.py"), cfg["kokoro_lang"], str(AUDIO / lesson_id)],
                             input=json.dumps(request, ensure_ascii=False), capture_output=True, text=True,
                             timeout=600, env=env)
        if out.returncode != 0:
            print(f"audio failed for {lesson_id}: {out.stderr.strip()[-400:]}")
    except Exception as e:
        print(f"audio failed for {lesson_id}: {e}")


def audio_lines(lesson_id, n):
    return [(AUDIO / lesson_id / f"{i}.wav").exists() for i in range(n)]
