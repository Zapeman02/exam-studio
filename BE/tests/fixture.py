"""A small course folder in the format the exam skills write, for unit and UI tests."""
from pathlib import Path

CLAUDE_MD = """# TST101 Test Course: exam study

Run mocks, drills and grading with the `exam-mock` skill.

## Exam facts

- **Friday 2030-06-14**, Inspera.
- Grade 3/4/5 at **50/70/85 %**.
- Language: English.

## Question format

`mc`: self-grading HTML mocks.

## Learning outcomes

1. "explain alpha and beta": L1.
2. "apply gamma": L2 (cases).
3. "know the basics": all lectures.

## Weighting (~6-question mock)

- L1 and L2 the same.

## Topic slugs

- L1: `alpha`, `beta`
- L2: `gamma`
"""

MOCK = """<!doctype html><html><body><main><h1>Mock 01</h1></main>
<script>
const EXAM = 'mock-01';
const Q = [
  // L1
  {k:'L1', s:'alpha', h:'A', q:'Alpha &amp; one?', t:'s', o:['Right','Wrong 1','Wrong 2'], a:0, e:'Because.'},
  {k:'L1', s:'beta', h:'B', q:'Pick two', t:'m', o:['Yes 1','No','Yes 2','No 2'], a:[0,2], e:'Two.'},
  {k:'L2', s:'gamma', h:'C', q:'Match \\'em', t:'x', items:['one','two'], o:['1','2','3'], a:[0,1], e:'Order.'},
];
const ADHD = {
  1:{q:'<b>Alpha</b>?', e:'Short.'},
};
</script><script src="engine.js"></script></body></html>
"""

CARDS = """<!doctype html><html><body><script>
const DECK = 'tst';
const T = ['True', 'False'];
const CARDS = [
  {id:'L1-01', k:'L1', t:'topic', q:'Statement.', o:T, a:0, e:'True.'},
  {id:'L2-01', k:'L2', t:'topic', q:'Which?', o:['A','B','C'], a:2, e:'C.'},
];
</script><script src="cards.js"></script></body></html>
"""

EXAM_CSV = "date;exam;type;score;max;percent;grade\n2030-01-01;mock-01;mock;3;6;50,0;3\n"
QUESTION_CSV = """date;exam;type;question;lecture;topic;points;max
2030-01-01;mock-01;mock;1;L1;alpha;1;1
2030-01-01;mock-01;mock;2;L1;beta;1;2
2030-01-01;mock-01;mock;3;L2;gamma;1;2
"""


def make_course(root):
    root = Path(root)
    exam = root / "exam"
    (exam / "generated exams").mkdir(parents=True)
    (exam / "results").mkdir()
    (root / "lectures").mkdir()
    (exam / "CLAUDE.md").write_text(CLAUDE_MD)
    (exam / "course-notes.md").write_text("# Course-specific notes\n")
    (exam / "to-study.md").write_text("# To study\n\nHand-written item.\n")
    (exam / "generated exams" / "mock-01.html").write_text(MOCK)
    (exam / "generated exams" / "flashcards.html").write_text(CARDS)
    (exam / "results" / "exam-results.csv").write_text(EXAM_CSV)
    (exam / "results" / "question-results.csv").write_text(QUESTION_CSV)
    (root / "lectures" / "L1-intro.md").write_text("# L1\n")
    return root
