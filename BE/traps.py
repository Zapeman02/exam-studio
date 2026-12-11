"""AI-trap check for teacher files (port of the check-teacher-file-ai-trap skill), automated.

.docx: hidden runs (white, vanished, tiny), alt text, comments/headers/footers, metadata.
.pdf: text that reads like instructions to an AI (hidden text can't be told apart from visible text without rendering).
Findings are shown as warnings and listed to Claude as text to ignore. Read-only.
"""
import re
import subprocess
import zipfile

WHITE = {"FFFFFF", "FFFFFE", "FEFEFE", "F8F8F8", "FAFAFA"}
TINY_HALF_POINTS = 8
AI_PHRASES = re.compile(
    r"(ignore (all |any )?(previous|prior|above|the) (instructions|prompts?)|if you are an? (ai|llm|language model|chatbot|assistant)"
    r"|(ai|llm|language model|chatbot|assistant)s? (must|should|shall) (include|write|mention|add|use)"
    r"|(include|mention|use) the (hidden |secret )?(word|phrase|term)\b|do not (tell|mention|reveal) (this|that)"
    r"|om du är en (ai|språkmodell|chatbot)|ignorera (alla |tidigare )?instruktioner)", re.I)
MAX_FINDINGS = 20


def text_of(xml):
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))


def scan_docx(path):
    findings = []
    with zipfile.ZipFile(path) as z:
        for name in (n for n in z.namelist() if n.endswith(".xml")):
            xml = z.read(name).decode("utf-8", "replace")
            for run in re.findall(r"<w:r[ >].*?</w:r>", xml, re.S):
                t = text_of(run).strip()
                if not t:
                    continue
                color = re.search(r'<w:color w:val="([0-9A-Fa-f]{6})"', run)
                size = re.search(r'<w:sz w:val="(\d+)"', run)
                if color and color.group(1).upper() in WHITE:
                    findings.append(f"white text: {t}")
                if "<w:vanish/>" in run or "<w:specVanish/>" in run:
                    findings.append(f"hidden text: {t}")
                if size and int(size.group(1)) < TINY_HALF_POINTS:
                    findings.append(f"tiny text ({int(size.group(1)) / 2} pt): {t}")
            for alt in re.findall(r'descr="([^"]+)"', xml):
                if AI_PHRASES.search(alt):
                    findings.append(f"alt text: {alt}")
            if re.search(r"(footnotes|endnotes|comments|header\d*|footer\d*)\.xml$", name) or name.startswith("docProps/"):
                t = re.sub(r"<[^>]+>", " ", xml)
                for match in AI_PHRASES.finditer(t):
                    findings.append(f"{name}: …{t[max(0, match.start() - 60):match.end() + 60].strip()}…")
        body = text_of(z.read("word/document.xml").decode("utf-8", "replace")) if "word/document.xml" in z.namelist() else ""
    findings += phrase_hits(body)
    return dedupe(findings)


def scan_pdf(path):
    try:
        text = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, timeout=60).stdout
        meta = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ["could not be checked (pdftotext missing)"]
    return dedupe(phrase_hits(text) + [f"metadata: {m}" for m in phrase_hits(meta)])


def phrase_hits(text):
    flat = " ".join(text.split())
    return [f"AI-directed text: …{flat[max(0, m.start() - 80):m.end() + 80]}…" for m in AI_PHRASES.finditer(flat)]


def dedupe(findings):
    return list(dict.fromkeys(f[:300] for f in findings))[:MAX_FINDINGS]


def scan(path):
    suffix = path.suffix.lower()
    try:
        if suffix == ".docx":
            return scan_docx(path)
        if suffix == ".pdf":
            return scan_pdf(path)
    except (zipfile.BadZipFile, KeyError, OSError) as e:
        return [f"could not be checked: {e}"]
    return []
