# Exam Studio

A local study app for university exams. Point it at a course folder (slides, readings, study guide, old exams) and it gives you mocks, drills, flashcards, weak spots and a predicted grade, with light gamification (XP, levels, streaks).

Claude writes the questions and flashcards from your course material through the [Claude Code](https://docs.anthropic.com/en/docs/claude-code) CLI. It only reads the course folder; the app never changes it.

## Requirements

- Python 3.10+ (standard library only, no packages)
- The `claude` CLI, installed and logged in
- Optional: `pdftotext` / `pdfinfo` (poppler) for the hidden-text check on PDFs
- Optional, macOS: Xcode command line tools to build the Mac app

## Run

**Linux, Windows or any OS** (in your browser):

```sh
git clone https://github.com/Zapeman02/exam-studio
cd exam-studio
python3 BE/server.py        # then open http://localhost:8770
```

In the browser, **New session** asks you to type the full path to your course folder (e.g. `/home/you/courses/security`).

**Linux:** the same works, or run `./exam-studio.sh`, which starts the server and opens it in a Chromium-based browser window (falls back to your default browser).

**macOS:** the same works, or double-click `Exam Studio.command`, or build a native app with a folder picker:

```sh
./mac/build.sh              # builds "Exam Studio.app" next to this README
```

The server stops by itself about three minutes after the last window closes, and kills any running Claude job when it does. `STUDIO_PORT` and `STUDIO_DATA` change the port and the data folder.

## How it works

1. **New session:** choose a course folder.
2. **Setup:** teacher files (.docx, .pdf) are checked for hidden text aimed at AI. Claude reads the folder and finds the exam date, format, grade limits, lectures, learning outcomes and what the lecturers stress. You fix anything wrong and answer what's missing.
3. **Build:** Claude writes a question bank and flashcards per lecture.
4. **Practice:** mocks and drills are drawn from the bank (unseen questions first, nothing repeats until the bank is used, weak spots win ties). Multiple choice is graded right away. "Generate more" adds new questions and reworded variants of your weak spots.

All data lives in `data/` in this folder (one subfolder per session). Deleting a session deletes only that.

### Optional: an existing `exam/` folder

If a course folder has an `exam/` folder in this format, the app can use it as starting info instead of a scan:

```
exam/CLAUDE.md                    course facts (## Exam facts, ## Question format, ## Topic slugs …)
exam/course-notes.md              your notes
exam/results/exam-results.csv     date;exam;type;score;max;percent;grade
exam/results/question-results.csv date;exam;type;question;lecture;topic;points;max
exam/generated exams/mock-NN.html mocks (const Q = [...]) become bank questions
exam/generated exams/flashcards.html  const CARDS = [...] becomes the deck
exam/slide-summary.html           shown under Course summary
```

## Other AI providers (planned, not built)

Today every AI call goes through the `claude` CLI, which reads the course files itself with its read-only tools. Supporting other providers (OpenAI, Gemini, a local model) with an API key would mean:

- One provider interface in `BE/claude.py` (`Jobs._claude` is the only place that calls the AI). Prompts and the JSON validation stay as they are.
- Because a plain API can't read files, the app would extract the text itself (`pdftotext` for PDFs, the .docx XML, .md as is) and put the relevant lecture files in the prompt.
- The key comes from an environment variable (e.g. `OPENAI_API_KEY`) or a local, gitignored settings file. It is never stored in the repo or the course folder.

## Development

```sh
python3 -m venv .venv
.venv/bin/pip install playwright
.venv/bin/playwright install chromium
./check.sh                  # unit tests + UI tests (no zsh? run: bash check.sh)
```

Layout: `BE/` Python server (`server.py` routes, `session.py` storage and import, `bank.py` drawing, `grading.py` scoring and XP, `claude.py` jobs and prompts, `traps.py` hidden-text check), `FE/` plain HTML/CSS/JS, `mac/` Swift wrapper, `e2e/` Playwright tests.
