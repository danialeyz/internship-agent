#!/usr/bin/env python3
"""Explainable, offline signals read from a job posting. Heuristics, not legal advice.

grade_signal(text, company, kind) -> (rank, label, reason)
  0 "no grades"  : the posting never mentions grades or transcripts
  1 "transcript" : asks for a transcript / Notenspiegel / Zeugnisse, or the employer is a large
                   company whose intern funnel is widely reported to screen on grades
  2 "grades"     : the posting sets a grade bar ("excellent grades", "sehr gute Noten", GPA)
  Use it to rank roles that judge you on what you built above roles that filter on grades.

clearance_signal(text, company) -> (rank, label, reason)
  For candidates without EU citizenship. Checks whether nationality may matter for the role.
  2 "high"  : the posting asks for citizenship, a security clearance (in Germany: SÜG), a government
              licence or US-person status, or the employer works in defence
  1 "check" : US-headquartered employer (US export-control "deemed export" rules can need a licence
              for some nationalities) or dual-use work (semiconductors, aerospace, optics), where
              EU export-control and sanctions screening is common
  0 "ok"    : nothing found
  Whether a "check" matters depends on your nationality: read the employer's export-control
  wording and ask the recruiter early.

The dashboard shows both as chips (fields gpa/gpa_why and nat/nat_why on a card or blue-ocean row).

Usage: posting_signals.py <job_posting.md> [--company NAME]
"""
import json
import re
import sys

BAR = re.compile(
    r"\bGPA\b|grade point|(excellent|outstanding|strong|very good|above[- ]average|top)\s+(academic\s+)?grades"
    r"|(excellent|outstanding|strong|very good|above[- ]average|top)\s+academic\s+(results|record|performance)"
    r"|(degree|studies|study|university)[^.\n]{0,160}with (excellent|outstanding|strong|very good|above[- ]average) (results|grades)"
    r"|academic (excellence|achievements?|record)|first[- ]class|top \d+ ?%|"
    r"(sehr )?gute[nr]? (Studien)?(noten|leistungen|studienleistungen|abschluss)|überdurchschnittlich\w* (noten|studien|leistung)"
    r"|hervorragende\w* (noten|studienleistungen|leistungen)|exzellente\w* (noten|studienleistungen)|notendurchschnitt|abschlussnote",
    re.I)
TRANSCRIPT = re.compile(
    r"transcripts?( of records)?|grade (report|sheet)|notenspiegel|notenübersicht|leistungsübersicht|leistungsnachweis|"
    r"zeugnisse|zeugniskopien|immatrikulationsbescheinigung und (noten|zeugnis)|academic records?", re.I)
SCREENERS = re.compile(
    r"google|alphabet|apple|microsoft|amazon|aws|nvidia|meta\b|mckinsey|boston consulting|\bbcg\b|bain|roland berger|oliver wyman|"
    r"deutsche bank|commerzbank|goldman|j\.?p\.? ?morgan|morgan stanley|ubs\b|allianz|munich re|zeiss|infineon|volkswagen|\bvw\b|bmw|"
    r"mercedes|siemens|\bsap\b|bosch|porsche", re.I)

TEXT_HIGH = re.compile(
    r"export[- ]control|exportkontroll|government licen[cs]e|\bITAR\b|deemed (re)?export|U\.?S\.? persons?\b|"
    r"security clearance|sicherheitsüberprüfung|sicherheitsueberpruefung|\bSÜG\b|\bÜ[123]\b|geheimschutz|VS-NfD|"
    r"(citizenship|staatsangehörigkeit)[^.\n]{0,60}(required|requirement|mandatory|must|erforderlich|voraussetzung|notwendig)|"
    r"(required|must (have|hold|be)|erforderlich|voraussetzung)[^.\n]{0,40}(citizenship|staatsangehörigkeit|staatsbürger)|"
    r"bundeswehr|verteidigung|defen[cs]e (industry|technology|sector|systems|electronics)|military|rüstung", re.I)
DEFENCE = re.compile(
    r"rheinmetall|hensoldt|airbus (defence|ds)\b|diehl|knds|krauss[- ]maffei wegmann|atlas elektronik|"
    r"lürssen|luerssen|naval vessels|\bnvl\b|mbda|thyssenkrupp marine|\btkms\b|helsing|quantum[- ]systems|arx robotics|"
    r"fraunhofer fkie|\biabg\b|\bbwi\b|tesat|heckler|\brenk\b|rohde ?& ?schwarz", re.I)
US_HQ = re.compile(
    r"\bamazon\b(?!en)|\baws\b|\bapple\b|\bgoogle\b|alphabet|microsoft|\bibm\b|\bintel\b|nvidia|databricks|\bmeta\b|"
    r"\bvisa\b|oracle|salesforce|\bcisco\b|\bqualcomm|\bamd\b|texas instruments|micron|palantir|snowflake|globalfoundries|"
    r"\buber\b|stripe", re.I)
DUAL_USE = re.compile(
    r"infineon|\bnxp\b|carl zeiss smt|zeiss smt|\basml\b|bosch semiconductor|x-fab|"
    r"\bairbus\b|\bohb\b|\bdlr\b|deutsches zentrum für luft|isar aerospace|rocket factory|"
    r"\bzeiss\b|trumpf|jenoptik|siemens energy", re.I)


def grade_signal(text, company="", kind=""):
    t = text or ""
    m = BAR.search(t)
    if m:
        return 2, "grades", f'asks for "{m.group(0).strip()[:60]}"'
    m = TRANSCRIPT.search(t)
    if m:
        return 1, "transcript", f'asks for "{m.group(0).strip()[:60]}"'
    if SCREENERS.search(company or ""):
        return 1, "transcript", "large employer known to screen on grades"
    if re.search(r"speculative|outreach|no posting", kind or "", re.I):
        return 0, "no grades", "direct outreach: portfolio and pitch, no grade form"
    return 0, "no grades", "posting never mentions grades or transcripts"


def clearance_signal(text, company=""):
    m = TEXT_HIGH.search(text or "")
    if m:
        return 2, "high", f'posting mentions "{m.group(0)}": citizenship or clearance screening likely'
    if DEFENCE.search(company or ""):
        return 2, "high", "defence employer: a security clearance is likely, which can exclude some nationalities"
    if US_HQ.search(company or ""):
        return 1, "check", "US company: US export-control rules can require a licence for some nationalities"
    if DUAL_USE.search(company or ""):
        return 1, "check", "dual-use / aerospace / semiconductor work: export-control screening is likely"
    return 0, "ok", "no citizenship, clearance or export-control signal found"


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    co = sys.argv[sys.argv.index("--company") + 1] if "--company" in sys.argv else ""
    g, c = grade_signal(text, co), clearance_signal(text, co)
    print(json.dumps({"grades": {"rank": g[0], "label": g[1], "why": g[2]},
                      "nationality": {"rank": c[0], "label": c[1], "why": c[2]}}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
