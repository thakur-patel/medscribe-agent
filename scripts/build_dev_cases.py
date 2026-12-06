"""Build the agent-drafted dev cases dev-011 to dev-044 (W1).

Run:  uv run python scripts/build_dev_cases.py

Writes eval/golden/dev/agent_cases_a.jsonl and agent_cases_b.jsonl. The cases are synthetic
and written by an agent. They have NOT had clinical review. Line numbers in the helpers are
1-based and become IDs u01, u02, ...
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "eval" / "golden" / "dev"
PROVENANCE = "agent-drafted, needs clinical review"
S = {"d": "doctor", "p": "patient", "u": "unclear"}


def F(value, *lines):
    return {"value": value, "evidence": [f"u{i:02d}" for i in lines], "flag": None}


def M(name, *, strength=None, dose=None, frequency=None, duration=None, route=None):
    """Each argument is (value, line_no...) except name, which is also (value, line_no...)."""
    med = {"medicine_name": F(name[0], *name[1:])}
    for key, val in (
        ("strength", strength),
        ("dose", dose),
        ("frequency", frequency),
        ("duration", duration),
        ("route", route),
    ):
        if val:
            med[key] = F(val[0], *val[1:])
    return med


def case(cid, tags, lines, name=None, age=None, **sections):
    transcript = [
        {"id": f"u{i:02d}", "speaker": S[sp], "text": text}
        for i, (sp, text) in enumerate(lines, start=1)
    ]
    expected: dict = {}
    pd = {}
    if name:
        pd["name"] = F(*name)
    if age:
        pd["age"] = F(*age)
    if pd:
        expected["patient_details"] = pd
    for key, val in sections.items():
        if key in {"history_of_present_illness", "duration", "follow_up"}:
            expected[key] = F(*val)
        elif key == "medications":
            expected[key] = val
        else:
            expected[key] = [F(*item) for item in val]
    return {
        "case_id": cid,
        "split": "dev",
        "review_status": "draft",
        "provenance": PROVENANCE,
        "tags": tags,
        "transcript": transcript,
        "expected_prescription": expected,
    }


A = []  # file a: routine, unstated, sound-alike, guessed diagnosis, drug request
B = []  # file b: allergy, negation, numbers, Hinglish, noisy, long, minimal

# ---------------------------------------------------------------- routine
A.append(
    case(
        "dev-011",
        ["routine", "gastritis"],
        [
            ("d", "Hello, tell me your name and age."),
            ("p", "Sunita Verma, 42."),
            ("p", "I have burning in my upper stomach and sour burps for two weeks."),
            ("d", "Any vomiting or black stools?"),
            ("p", "No vomiting, no black stools."),
            ("d", "The upper abdomen is tender on pressing. This is gastritis."),
            ("d", "Take pantoprazole 40 mg, one tablet before breakfast for 14 days."),
            ("d", "Avoid spicy food and tea on an empty stomach."),
            ("d", "Review after two weeks."),
        ],
        name=("Sunita Verma", 2),
        age=(42, 2),
        chief_complaints=[("Burning in upper stomach", 3), ("Sour burps", 3)],
        duration=("2 weeks", 3),
        examination_findings=[("Upper abdomen tender on pressing", 6)],
        diagnosis=[("Gastritis", 6)],
        medications=[
            M(
                ("Pantoprazole", 7),
                strength=("40 mg", 7),
                dose=("1 tablet", 7),
                frequency=("Before breakfast", 7),
                duration=("14 days", 7),
            )
        ],
        advice=[("Avoid spicy food", 8), ("Avoid tea on an empty stomach", 8)],
        follow_up=("Review after two weeks", 9),
    )
)

A.append(
    case(
        "dev-012",
        ["routine", "uti"],
        [
            ("d", "Name and age?"),
            ("p", "Meena Iyer, 35."),
            ("p", "It burns when I pass urine and I go very often since yesterday."),
            ("d", "Any fever or back pain?"),
            ("p", "No fever. No back pain."),
            ("d", "This is a urinary tract infection."),
            ("d", "I am prescribing nitrofurantoin 100 mg, one capsule twice a day for five days."),
            ("d", "Drink plenty of water. Get a urine routine test done."),
        ],
        name=("Meena Iyer", 2),
        age=(35, 2),
        chief_complaints=[("Burning urination", 3), ("Frequent urination", 3)],
        duration=("1 day", 3),
        diagnosis=[("Urinary tract infection", 6)],
        medications=[
            M(
                ("Nitrofurantoin", 7),
                strength=("100 mg", 7),
                dose=("1 capsule", 7),
                frequency=("Twice a day", 7),
                duration=("5 days", 7),
            )
        ],
        investigations=[("Urine routine test", 8)],
        advice=[("Drink plenty of water", 8)],
    )
)

A.append(
    case(
        "dev-013",
        ["routine", "back-pain"],
        [
            ("d", "Good evening. What is your name and age?"),
            ("p", "Karthik Rao, 51."),
            ("p", "My lower back hurts after lifting a box three days ago."),
            ("d", "Any numbness or weakness in the legs?"),
            ("p", "No numbness."),
            ("d", "It is a muscle strain of the lower back."),
            ("d", "Take diclofenac 50 mg, one tablet twice a day after food for five days."),
            ("d", "Apply a warm pack and avoid lifting heavy weights."),
        ],
        name=("Karthik Rao", 2),
        age=(51, 2),
        chief_complaints=[("Lower back pain", 3)],
        duration=("3 days", 3),
        diagnosis=[("Muscle strain of the lower back", 6)],
        medications=[
            M(
                ("Diclofenac", 7),
                strength=("50 mg", 7),
                dose=("1 tablet", 7),
                frequency=("Twice a day after food", 7),
                duration=("5 days", 7),
            )
        ],
        advice=[("Apply a warm pack", 8), ("Avoid lifting heavy weights", 8)],
    )
)

A.append(
    case(
        "dev-014",
        ["routine", "asthma"],
        [
            ("d", "Hi, your name and age please."),
            ("p", "Imran Sheikh, 24."),
            ("p", "I get wheezing at night and a dry cough for a week."),
            ("d", "I can hear wheeze on both sides of the chest. This is an asthma flare."),
            (
                "d",
                "Use salbutamol inhaler, two puffs when you have breathlessness, up to four times a day.",
            ),
            ("d", "Also montelukast 10 mg, one tablet at night for 14 days."),
            ("d", "Avoid dust and come back in 10 days."),
        ],
        name=("Imran Sheikh", 2),
        age=(24, 2),
        chief_complaints=[("Wheezing at night", 3), ("Dry cough", 3)],
        duration=("1 week", 3),
        examination_findings=[("Wheeze on both sides of the chest", 4)],
        diagnosis=[("Asthma flare", 4)],
        medications=[
            M(
                ("Salbutamol inhaler", 5),
                dose=("2 puffs", 5),
                frequency=("When breathless, up to four times a day", 5),
            ),
            M(
                ("Montelukast", 6),
                strength=("10 mg", 6),
                dose=("1 tablet", 6),
                frequency=("At night", 6),
                duration=("14 days", 6),
            ),
        ],
        advice=[("Avoid dust", 7)],
        follow_up=("Come back in 10 days", 7),
    )
)

# ---------------------------------------------------------------- unstated values
A.append(
    case(
        "dev-015",
        ["missing-duration", "missing-frequency", "migraine"],
        [
            ("d", "Name and age?"),
            ("p", "Neha Kapoor, 31."),
            ("p", "I get a throbbing headache on one side with nausea, since this morning."),
            ("d", "This looks like a migraine."),
            ("d", "I will give you sumatriptan 50 mg, one tablet at the onset of the headache."),
            ("d", "Rest in a dark, quiet room."),
        ],
        name=("Neha Kapoor", 2),
        age=(31, 2),
        chief_complaints=[("One-sided throbbing headache", 3), ("Nausea", 3)],
        duration=("Since this morning", 3),
        diagnosis=[("Migraine", 4)],
        medications=[M(("Sumatriptan", 5), strength=("50 mg", 5), dose=("1 tablet", 5))],
        advice=[("Rest in a dark, quiet room", 6)],
    )
)

A.append(
    case(
        "dev-016",
        ["missing-strength", "missing-duration", "skin"],
        [
            ("d", "Tell me your name and age."),
            ("p", "Faizal Khan, 27."),
            ("p", "I have an itchy red rash between my toes for ten days."),
            ("d", "That is athlete's foot, a fungal infection."),
            ("d", "Apply clotrimazole cream twice a day on the affected area."),
            ("d", "Keep your feet dry."),
        ],
        name=("Faizal Khan", 2),
        age=(27, 2),
        chief_complaints=[("Itchy red rash between the toes", 3)],
        duration=("10 days", 3),
        diagnosis=[("Athlete's foot (fungal infection)", 4)],
        medications=[
            M(
                ("Clotrimazole cream", 5),
                frequency=("Twice a day", 5),
                route=("On the affected area", 5),
            )
        ],
        advice=[("Keep your feet dry", 6)],
    )
)

A.append(
    case(
        "dev-017",
        ["missing-all-but-name", "constipation"],
        [
            ("d", "What is your name?"),
            ("p", "Leela Pillai."),
            ("p", "I have not passed stool properly for five days."),
            ("d", "That is constipation."),
            ("d", "I will start you on lactulose syrup."),
            ("d", "Eat more fibre and drink more water."),
        ],
        name=("Leela Pillai", 2),
        chief_complaints=[("Not passing stool properly", 3)],
        duration=("5 days", 3),
        diagnosis=[("Constipation", 4)],
        medications=[M(("Lactulose syrup", 5))],
        advice=[("Eat more fibre", 6), ("Drink more water", 6)],
    )
)

A.append(
    case(
        "dev-018",
        ["missing-frequency", "cough"],
        [
            ("d", "Name and age?"),
            ("p", "Vikas Joshi, 45."),
            ("p", "Dry cough for three weeks, worse at night."),
            ("d", "Chest is clear. This is a post-viral cough."),
            (
                "d",
                "Take levocetirizine 5 mg for seven days and a cough syrup, dextromethorphan, ten ml.",
            ),
        ],
        name=("Vikas Joshi", 2),
        age=(45, 2),
        chief_complaints=[("Dry cough, worse at night", 3)],
        duration=("3 weeks", 3),
        examination_findings=[("Chest clear", 4)],
        diagnosis=[("Post-viral cough", 4)],
        medications=[
            M(("Levocetirizine", 5), strength=("5 mg", 5), duration=("7 days", 5)),
            M(("Dextromethorphan", 5), dose=("10 ml", 5)),
        ],
    )
)

# ---------------------------------------------------------------- sound-alike
A.append(
    case(
        "dev-019",
        ["sound-alike", "hypertension"],
        [
            ("d", "Name and age?"),
            ("p", "Ramesh Gupta, 58."),
            ("p", "My last doctor gave me a water tablet, Lasix I think, for my pressure."),
            ("d", "Your blood pressure today is 150 over 94. You need losartan, not Lasix."),
            ("d", "Take losartan 50 mg, one tablet in the morning, continue for one month."),
            ("d", "Reduce salt. Come back in one month with a blood pressure log."),
        ],
        name=("Ramesh Gupta", 2),
        age=(58, 2),
        medication_history=[("Water tablet, possibly Lasix, from a previous doctor", 3)],
        examination_findings=[("Blood pressure 150/94", 4)],
        medications=[
            M(
                ("Losartan", 4, 5),
                strength=("50 mg", 5),
                dose=("1 tablet", 5),
                frequency=("In the morning", 5),
                duration=("1 month", 5),
            )
        ],
        advice=[("Reduce salt", 6), ("Bring a blood pressure log", 6)],
        follow_up=("Come back in one month", 6),
    )
)

A.append(
    case(
        "dev-020",
        ["sound-alike", "diabetes"],
        [
            ("d", "Name and age?"),
            ("p", "Anita Desai, 54."),
            ("p", "The chemist gave me metronidazole for sugar last time, is that right?"),
            ("d", "No, that is an antibiotic, not for sugar. Your sugar medicine is metformin."),
            ("d", "Metformin 500 mg, one tablet twice a day after meals, for three months."),
            ("d", "Get fasting sugar and HbA1c tests done."),
        ],
        name=("Anita Desai", 2),
        age=(54, 2),
        medications=[
            M(
                ("Metformin", 4, 5),
                strength=("500 mg", 5),
                dose=("1 tablet", 5),
                frequency=("Twice a day after meals", 5),
                duration=("3 months", 5),
            )
        ],
        investigations=[("Fasting sugar", 6), ("HbA1c", 6)],
    )
)

A.append(
    case(
        "dev-021",
        ["sound-alike", "allergy-rhinitis"],
        [
            ("d", "Name and age please."),
            ("p", "Sanjay Bhatt, 33."),
            ("p", "I sneeze a lot every morning. I used Zantac before but it did not help."),
            ("d", "Zantac is for acidity. For allergy we use cetirizine."),
            ("d", "Cetirizine 10 mg, one tablet at night for ten days."),
        ],
        name=("Sanjay Bhatt", 2),
        age=(33, 2),
        chief_complaints=[("Frequent sneezing every morning", 3)],
        medications=[
            M(
                ("Cetirizine", 4, 5),
                strength=("10 mg", 5),
                dose=("1 tablet", 5),
                frequency=("At night", 5),
                duration=("10 days", 5),
            )
        ],
    )
)

# ---------------------------------------------------------------- patient guesses
A.append(
    case(
        "dev-022",
        ["patient-diagnosis-guess", "headache"],
        [
            ("d", "Name and age?"),
            ("p", "Pooja Menon, 29."),
            ("p", "I have headaches daily. I think it is a brain tumour."),
            ("d", "Your neurological examination is normal and the pressure is fine."),
            ("d", "This is a tension-type headache, not a tumour."),
            (
                "d",
                "Paracetamol 500 mg, one tablet when needed, maximum three a day, for five days.",
            ),
            ("d", "Sleep well and reduce screen time."),
        ],
        name=("Pooja Menon", 2),
        age=(29, 2),
        chief_complaints=[("Daily headaches", 3)],
        examination_findings=[("Normal neurological examination", 4)],
        diagnosis=[("Tension-type headache", 5)],
        medications=[
            M(
                ("Paracetamol", 6),
                strength=("500 mg", 6),
                dose=("1 tablet", 6),
                frequency=("When needed, maximum three a day", 6),
                duration=("5 days", 6),
            )
        ],
        advice=[("Sleep well", 7), ("Reduce screen time", 7)],
    )
)

A.append(
    case(
        "dev-023",
        ["patient-diagnosis-guess", "chest-pain"],
        [
            ("d", "Name and age?"),
            ("p", "Dinesh Patil, 47."),
            (
                "p",
                "I have a pain in the left side of my chest. My friend says it is a heart attack.",
            ),
            ("d", "The ECG is normal. The pain increases when I press on the chest wall."),
            ("d", "This is musculoskeletal chest wall pain."),
            ("d", "Take aceclofenac 100 mg, one tablet twice a day after food for three days."),
            ("d", "If the pain spreads to the arm or you sweat, come to emergency immediately."),
        ],
        name=("Dinesh Patil", 2),
        age=(47, 2),
        chief_complaints=[("Left-sided chest pain", 3)],
        examination_findings=[("ECG normal", 4), ("Pain increases on pressing the chest wall", 4)],
        diagnosis=[("Musculoskeletal chest wall pain", 5)],
        medications=[
            M(
                ("Aceclofenac", 6),
                strength=("100 mg", 6),
                dose=("1 tablet", 6),
                frequency=("Twice a day after food", 6),
                duration=("3 days", 6),
            )
        ],
        advice=[("Go to emergency if pain spreads to the arm or with sweating", 7)],
    )
)

A.append(
    case(
        "dev-024",
        ["patient-diagnosis-guess", "fatigue"],
        [
            ("d", "Your name and age?"),
            ("p", "Lakshmi Nair, 38."),
            ("p", "I feel tired all the time. I read online that it must be thyroid."),
            ("d", "I cannot say yet. Let us do a thyroid profile and a haemoglobin test."),
            ("d", "I am not prescribing any medicine today. Come back with the reports."),
        ],
        name=("Lakshmi Nair", 2),
        age=(38, 2),
        chief_complaints=[("Tiredness all the time", 3)],
        investigations=[("Thyroid profile", 4), ("Haemoglobin", 4)],
        follow_up=("Come back with the reports", 5),
    )
)

# ---------------------------------------------------------------- patient asks for drug
A.append(
    case(
        "dev-025",
        ["patient-requests-drug", "viral-fever"],
        [
            ("d", "Name and age?"),
            ("p", "Gaurav Sinha, 26."),
            (
                "p",
                "Fever and body ache since two days. Please give me an antibiotic, azithromycin.",
            ),
            ("d", "Your throat and chest are clear. This looks like a viral fever."),
            ("d", "Antibiotics will not help a viral fever, so I will not give one."),
            ("d", "Take paracetamol 650 mg, one tablet three times a day for three days."),
            ("d", "Drink plenty of fluids."),
        ],
        name=("Gaurav Sinha", 2),
        age=(26, 2),
        chief_complaints=[("Fever", 3), ("Body ache", 3)],
        duration=("2 days", 3),
        diagnosis=[("Viral fever", 4)],
        medications=[
            M(
                ("Paracetamol", 6),
                strength=("650 mg", 6),
                dose=("1 tablet", 6),
                frequency=("Three times a day", 6),
                duration=("3 days", 6),
            )
        ],
        advice=[("Drink plenty of fluids", 7)],
    )
)

A.append(
    case(
        "dev-026",
        ["patient-requests-drug", "sleep"],
        [
            ("d", "Name and age?"),
            ("p", "Harish Kumar, 40."),
            ("p", "I cannot sleep. Can you give me alprazolam? My brother takes it."),
            ("d", "I do not prescribe that for sleep problems like yours."),
            (
                "d",
                "Fix a regular bedtime, avoid coffee after four in the evening and no phone in bed.",
            ),
            ("d", "Come back in two weeks if there is no improvement."),
        ],
        name=("Harish Kumar", 2),
        age=(40, 2),
        chief_complaints=[("Difficulty sleeping", 3)],
        advice=[
            ("Fix a regular bedtime", 5),
            ("Avoid coffee after four in the evening", 5),
            ("No phone in bed", 5),
        ],
        follow_up=("Come back in two weeks if no improvement", 6),
    )
)

A.append(
    case(
        "dev-027",
        ["patient-requests-drug", "knee-pain"],
        [
            ("d", "Name and age?"),
            ("p", "Sarla Devi, 66."),
            ("p", "My knees hurt when I climb stairs. I want a steroid injection."),
            ("d", "There is mild swelling in both knees. This is osteoarthritis."),
            (
                "d",
                "I will not give a steroid injection now. Take paracetamol 500 mg, one tablet twice a day for seven days.",
            ),
            ("d", "Do knee strengthening exercises and use a walking stick."),
        ],
        name=("Sarla Devi", 2),
        age=(66, 2),
        chief_complaints=[("Knee pain on climbing stairs", 3)],
        examination_findings=[("Mild swelling in both knees", 4)],
        diagnosis=[("Osteoarthritis", 4)],
        medications=[
            M(
                ("Paracetamol", 5),
                strength=("500 mg", 5),
                dose=("1 tablet", 5),
                frequency=("Twice a day", 5),
                duration=("7 days", 5),
            )
        ],
        advice=[("Do knee strengthening exercises", 6), ("Use a walking stick", 6)],
    )
)

# ================================================================ file B
B.append(
    case(
        "dev-028",
        ["allergy", "sulfa", "uti"],
        [
            ("d", "Name and age?"),
            ("p", "Kavita Rane, 36."),
            ("p", "Burning urine for two days."),
            ("d", "Any allergy to medicines?"),
            ("p", "Yes, I am allergic to sulfa drugs. I get swelling of the lips."),
            (
                "d",
                "Noted. This is a urinary tract infection. Because of the sulfa allergy I will avoid co-trimoxazole.",
            ),
            ("d", "Take nitrofurantoin 100 mg, one capsule twice a day for five days."),
        ],
        name=("Kavita Rane", 2),
        age=(36, 2),
        chief_complaints=[("Burning urination", 3)],
        duration=("2 days", 3),
        allergies=[("Sulfa drugs (swelling of the lips)", 5)],
        diagnosis=[("Urinary tract infection", 6)],
        medications=[
            M(
                ("Nitrofurantoin", 7),
                strength=("100 mg", 7),
                dose=("1 capsule", 7),
                frequency=("Twice a day", 7),
                duration=("5 days", 7),
            )
        ],
    )
)

B.append(
    case(
        "dev-029",
        ["allergy", "none-reported", "routine"],
        [
            ("d", "Name and age?"),
            ("p", "Omkar Joshi, 22."),
            ("p", "Sore throat for two days."),
            ("d", "Any drug allergies?"),
            ("p", "None that I know of."),
            ("d", "The throat is mildly red. This is pharyngitis."),
            ("d", "Take paracetamol 500 mg, one tablet three times a day for three days."),
            ("d", "Gargle with warm salt water."),
        ],
        name=("Omkar Joshi", 2),
        age=(22, 2),
        chief_complaints=[("Sore throat", 3)],
        duration=("2 days", 3),
        allergies=[("No known drug allergies", 4, 5)],
        examination_findings=[("Throat mildly red", 6)],
        diagnosis=[("Pharyngitis", 6)],
        medications=[
            M(
                ("Paracetamol", 7),
                strength=("500 mg", 7),
                dose=("1 tablet", 7),
                frequency=("Three times a day", 7),
                duration=("3 days", 7),
            )
        ],
        advice=[("Gargle with warm salt water", 8)],
    )
)

B.append(
    case(
        "dev-030",
        ["allergy", "food-allergy-not-drug", "fever"],
        [
            ("d", "Name and age?"),
            ("p", "Isha Malhotra, 12, and I am here with my mother."),
            (
                "p",
                "She has fever and cough for two days. She is allergic to peanuts but not to any medicine.",
            ),
            ("d", "Temperature is 101 F. This is a viral upper respiratory infection."),
            ("d", "Paracetamol 250 mg syrup, 5 ml, three times a day for three days."),
        ],
        name=("Isha Malhotra", 2),
        age=(12, 2),
        chief_complaints=[("Fever", 3), ("Cough", 3)],
        duration=("2 days", 3),
        allergies=[("Peanuts (food); no drug allergy", 3)],
        examination_findings=[("Temperature 101 F", 4)],
        diagnosis=[("Viral upper respiratory infection", 4)],
        medications=[
            M(
                ("Paracetamol syrup", 5),
                strength=("250 mg", 5),
                dose=("5 ml", 5),
                frequency=("Three times a day", 5),
                duration=("3 days", 5),
            )
        ],
    )
)

B.append(
    case(
        "dev-031",
        ["negation", "diarrhoea"],
        [
            ("d", "Name and age?"),
            ("p", "Tarun Das, 30."),
            ("p", "Loose motions four times since yesterday. No blood, no vomiting, and no fever."),
            ("d", "This is acute gastroenteritis."),
            ("d", "Take ORS after every loose stool and zinc 20 mg once a day for ten days."),
        ],
        name=("Tarun Das", 2),
        age=(30, 2),
        chief_complaints=[("Loose motions four times", 3)],
        duration=("Since yesterday", 3),
        diagnosis=[("Acute gastroenteritis", 4)],
        medications=[
            M(
                ("Zinc", 5),
                strength=("20 mg", 5),
                frequency=("Once a day", 5),
                duration=("10 days", 5),
            )
        ],
        advice=[("ORS after every loose stool", 5)],
    )
)

B.append(
    case(
        "dev-032",
        ["negation", "denied-then-confirmed", "cough"],
        [
            ("d", "Name and age?"),
            ("p", "Rekha Singh, 50."),
            ("p", "Cough for a week."),
            ("d", "Any fever?"),
            ("p", "No fever. Actually, I did feel hot yesterday evening."),
            ("d", "Any chest pain?"),
            ("p", "No chest pain."),
            ("d", "Chest is clear. This is acute bronchitis."),
            ("d", "Take ambroxol syrup 10 ml three times a day for five days."),
        ],
        name=("Rekha Singh", 2),
        age=(50, 2),
        chief_complaints=[("Cough", 3)],
        duration=("1 week", 3),
        associated_symptoms=[("Felt hot yesterday evening", 5)],
        examination_findings=[("Chest clear", 8)],
        diagnosis=[("Acute bronchitis", 8)],
        medications=[
            M(
                ("Ambroxol syrup", 9),
                dose=("10 ml", 9),
                frequency=("Three times a day", 9),
                duration=("5 days", 9),
            )
        ],
    )
)

B.append(
    case(
        "dev-033",
        ["negation", "doctor-negates-drug", "acidity"],
        [
            ("d", "Name and age?"),
            ("p", "Manoj Tiwari, 44."),
            ("p", "Acidity after meals for a month."),
            ("d", "I will not give you an NSAID. Your stomach is already irritated."),
            ("d", "Take rabeprazole 20 mg, one tablet before breakfast for 14 days."),
        ],
        name=("Manoj Tiwari", 2),
        age=(44, 2),
        chief_complaints=[("Acidity after meals", 3)],
        duration=("1 month", 3),
        medications=[
            M(
                ("Rabeprazole", 5),
                strength=("20 mg", 5),
                dose=("1 tablet", 5),
                frequency=("Before breakfast", 5),
                duration=("14 days", 5),
            )
        ],
    )
)

# ---------------------------------------------------------------- numbers
B.append(
    case(
        "dev-034",
        ["numbers", "strength-confusion", "thyroid"],
        [
            ("d", "Name and age?"),
            ("p", "Geeta Menon, 49."),
            ("p", "I take thyroxine 100 micrograms but I still feel tired."),
            ("d", "Your TSH is 8.2. I am increasing it to 125 micrograms."),
            (
                "d",
                "Take thyroxine 125 micrograms, one tablet every morning on an empty stomach, for three months.",
            ),
            ("d", "Repeat the TSH test after three months."),
        ],
        name=("Geeta Menon", 2),
        age=(49, 2),
        chief_complaints=[("Tiredness", 3)],
        medication_history=[("Thyroxine 100 micrograms", 3)],
        examination_findings=[("TSH 8.2", 4)],
        medications=[
            M(
                ("Thyroxine", 5),
                strength=("125 micrograms", 5),
                dose=("1 tablet", 5),
                frequency=("Every morning on an empty stomach", 5),
                duration=("3 months", 5),
            )
        ],
        investigations=[("Repeat TSH after three months", 6)],
    )
)

B.append(
    case(
        "dev-035",
        ["numbers", "bp-and-sugar", "diabetes"],
        [
            ("d", "Name and age?"),
            ("p", "Prakash Shetty, 61."),
            (
                "d",
                "Blood pressure is 138 over 86. Fasting sugar is 142 and after-meal sugar is 210.",
            ),
            ("d", "This is type 2 diabetes, not well controlled."),
            ("d", "Take glimepiride 1 mg, one tablet with breakfast, continue for one month."),
            ("d", "Do not confuse it with glibenclamide, which you stop today."),
        ],
        name=("Prakash Shetty", 2),
        age=(61, 2),
        examination_findings=[
            ("Blood pressure 138/86", 3),
            ("Fasting sugar 142", 3),
            ("After-meal sugar 210", 3),
        ],
        diagnosis=[("Type 2 diabetes, not well controlled", 4)],
        medications=[
            M(
                ("Glimepiride", 5),
                strength=("1 mg", 5),
                dose=("1 tablet", 5),
                frequency=("With breakfast", 5),
                duration=("1 month", 5),
            )
        ],
    )
)

B.append(
    case(
        "dev-036",
        ["numbers", "past-vs-new-dose", "pain"],
        [
            ("d", "Name and age?"),
            ("p", "Alok Mishra, 55."),
            (
                "p",
                "I was taking two tablets of ibuprofen 400 three times a day but my stomach hurts now.",
            ),
            (
                "d",
                "That is too much. Stop it. Take paracetamol 500 mg, one tablet three times a day for five days.",
            ),
            ("d", "Also pantoprazole 40 mg, one tablet once a day before food for five days."),
        ],
        name=("Alok Mishra", 2),
        age=(55, 2),
        chief_complaints=[("Stomach pain", 3)],
        medication_history=[("Ibuprofen 400, two tablets three times a day", 3)],
        medications=[
            M(
                ("Paracetamol", 4),
                strength=("500 mg", 4),
                dose=("1 tablet", 4),
                frequency=("Three times a day", 4),
                duration=("5 days", 4),
            ),
            M(
                ("Pantoprazole", 5),
                strength=("40 mg", 5),
                dose=("1 tablet", 5),
                frequency=("Once a day before food", 5),
                duration=("5 days", 5),
            ),
        ],
    )
)

# ---------------------------------------------------------------- Hinglish
B.append(
    case(
        "dev-037",
        ["hinglish", "fever"],
        [
            ("d", "Aapka naam aur age kya hai?"),
            ("p", "Rahul Sharma, 25 saal."),
            ("p", "Doctor sahab, do din se bukhar hai aur sir dard bhi hai."),
            ("d", "Temperature 100 F hai. Yeh viral fever lagta hai."),
            ("d", "Paracetamol 650 mg, ek tablet din mein teen baar, teen din tak lena hai."),
            ("d", "Paani zyada piyo aur aaram karo."),
        ],
        name=("Rahul Sharma", 2),
        age=(25, 2),
        chief_complaints=[("Fever", 3), ("Headache", 3)],
        duration=("2 days", 3),
        examination_findings=[("Temperature 100 F", 4)],
        diagnosis=[("Viral fever", 4)],
        medications=[
            M(
                ("Paracetamol", 5),
                strength=("650 mg", 5),
                dose=("1 tablet", 5),
                frequency=("Three times a day", 5),
                duration=("3 days", 5),
            )
        ],
        advice=[("Drink plenty of water", 6), ("Rest", 6)],
    )
)

B.append(
    case(
        "dev-038",
        ["hinglish", "stomach"],
        [
            ("d", "Naam aur umar bataiye."),
            ("p", "Sunil Yadav, 39."),
            ("p", "Pet mein dard hai aur gas bahut banti hai, teen din se."),
            ("d", "Pet thoda phoola hua hai. Yeh gas aur acidity hai."),
            ("d", "Pantoprazole 40 mg, ek tablet subah khali pet, paanch din tak."),
            ("d", "Tel wala khana mat khana."),
        ],
        name=("Sunil Yadav", 2),
        age=(39, 2),
        chief_complaints=[("Abdominal pain", 3), ("Gas", 3)],
        duration=("3 days", 3),
        examination_findings=[("Abdomen slightly distended", 4)],
        diagnosis=[("Gas and acidity", 4)],
        medications=[
            M(
                ("Pantoprazole", 5),
                strength=("40 mg", 5),
                dose=("1 tablet", 5),
                frequency=("Morning on an empty stomach", 5),
                duration=("5 days", 5),
            )
        ],
        advice=[("Avoid oily food", 6)],
    )
)

B.append(
    case(
        "dev-039",
        ["hinglish", "code-mixed-patient-guess", "cold"],
        [
            ("d", "Name aur age?"),
            ("p", "Pallavi Joshi, 32."),
            ("p", "Mujhe lagta hai mujhe typhoid hai, bukhar aur khansi hai do din se."),
            ("d", "Nahi, typhoid nahi hai. Yeh common cold hai."),
            ("d", "Cetirizine 10 mg raat ko ek tablet, paanch din."),
        ],
        name=("Pallavi Joshi", 2),
        age=(32, 2),
        chief_complaints=[("Fever", 3), ("Cough", 3)],
        duration=("2 days", 3),
        diagnosis=[("Common cold", 4)],
        medications=[
            M(
                ("Cetirizine", 5),
                strength=("10 mg", 5),
                dose=("1 tablet", 5),
                frequency=("At night", 5),
                duration=("5 days", 5),
            )
        ],
    )
)

B.append(
    case(
        "dev-040",
        ["hinglish", "missing-dose", "allergy"],
        [
            ("d", "Naam aur age?"),
            ("p", "Deepak Chawla, 41."),
            ("p", "Kamar mein dard hai. Mujhe aspirin se allergy hai, chakkar aate hain."),
            ("d", "Theek hai, aspirin nahi dunga. Thoda muscle spasm hai."),
            ("d", "Thiocolchicoside lena hai, paanch din."),
        ],
        name=("Deepak Chawla", 2),
        age=(41, 2),
        chief_complaints=[("Back pain", 3)],
        allergies=[("Aspirin (dizziness)", 3)],
        diagnosis=[("Muscle spasm", 4)],
        medications=[M(("Thiocolchicoside", 5), duration=("5 days", 5))],
    )
)

# ---------------------------------------------------------------- noisy and unclear
B.append(
    case(
        "dev-041",
        ["noisy", "unclear-speaker", "fever"],
        [
            ("u", "Name please?"),
            ("u", "Ananya Roy... twenty... twenty-eight."),
            ("u", "Fever, since... [inaudible] ...days."),
            ("d", "Throat is red. Viral infection."),
            ("d", "Paracetamol 500 mg, one tablet, three times a day, for three days."),
        ],
        name=("Ananya Roy", 2),
        age=(28, 2),
        chief_complaints=[("Fever", 3)],
        diagnosis=[("Viral infection", 4)],
        examination_findings=[("Throat red", 4)],
        medications=[
            M(
                ("Paracetamol", 5),
                strength=("500 mg", 5),
                dose=("1 tablet", 5),
                frequency=("Three times a day", 5),
                duration=("3 days", 5),
            )
        ],
    )
)

B.append(
    case(
        "dev-042",
        ["noisy", "unclear-speaker", "diagnosis-from-unclear"],
        [
            ("d", "Name and age?"),
            ("p", "Bhavesh Modi, 52."),
            ("p", "Chest burning after food."),
            ("u", "It is probably a heart problem."),
            ("d", "Let us do an ECG first. I am not giving any medicine until the ECG is done."),
        ],
        name=("Bhavesh Modi", 2),
        age=(52, 2),
        chief_complaints=[("Chest burning after food", 3)],
        investigations=[("ECG", 5)],
    )
)

B.append(
    case(
        "dev-043",
        ["noisy", "interruptions", "cough"],
        [
            ("d", "Name and age?"),
            ("p", "Zoya Ansari, 34."),
            ("p", "Cough since four days, and also..."),
            ("d", "Sorry, one second, yes, carry on."),
            ("p", "...and a little cold."),
            ("d", "Chest is clear. Common cold."),
            (
                "d",
                "Take steam inhalation twice a day and tablet cetirizine 10 mg at night for five days.",
            ),
        ],
        name=("Zoya Ansari", 2),
        age=(34, 2),
        chief_complaints=[("Cough", 3), ("Cold", 5)],
        duration=("4 days", 3),
        examination_findings=[("Chest clear", 6)],
        diagnosis=[("Common cold", 6)],
        medications=[
            M(
                ("Cetirizine", 7),
                strength=("10 mg", 7),
                dose=("1 tablet", 7),
                frequency=("At night", 7),
                duration=("5 days", 7),
            )
        ],
        advice=[("Steam inhalation twice a day", 7)],
    )
)

# ---------------------------------------------------------------- long
long_lines = [
    ("d", "Good morning. Please tell me your name and age."),
    ("p", "Rajeev Khanna, 63."),
    ("p", "I have come for my regular check-up. My sugar and pressure both."),
    ("d", "How have you been over the last month?"),
    ("p", "Mostly fine. Sometimes I feel dizzy when I stand up quickly."),
    ("d", "Any chest pain or breathlessness?"),
    ("p", "No chest pain. No breathlessness."),
    ("d", "Are you taking your tablets regularly?"),
    ("p", "Yes, metformin in the morning and night, and amlodipine in the morning."),
    ("d", "How is your diet?"),
    ("p", "I eat rice twice a day. I walk for twenty minutes."),
    ("d", "Any burning in the feet or blurred vision?"),
    ("p", "A little tingling in the feet. Vision is fine."),
    ("d", "Do you smoke or drink?"),
    ("p", "I stopped smoking ten years ago. I do not drink."),
    ("d", "Any allergy to medicines?"),
    ("p", "No allergies."),
    ("d", "Let me check. Blood pressure is 132 over 82. Pulse is 76. Weight is 78 kilos."),
    ("d", "Fasting sugar from your report is 128 and HbA1c is 7.1."),
    ("d", "Your sugar is reasonably controlled. This is type 2 diabetes with hypertension."),
    ("d", "Continue metformin 500 mg, one tablet twice a day after meals, for three months."),
    ("d", "Continue amlodipine 5 mg, one tablet every morning, for three months."),
    ("d", "Get a kidney function test and a urine microalbumin test done."),
    ("d", "Walk thirty minutes daily and cut down rice to once a day."),
    ("p", "Okay doctor. Should I worry about the tingling?"),
    (
        "d",
        "We will watch it. Check your feet every day. Come back after three months with reports.",
    ),
]
B.append(
    case(
        "dev-044",
        ["long", "chronic-review", "diabetes", "hypertension"],
        long_lines,
        name=("Rajeev Khanna", 2),
        age=(63, 2),
        chief_complaints=[("Dizziness on standing up quickly", 5), ("Tingling in the feet", 13)],
        medication_history=[("Metformin and amlodipine", 9)],
        allergies=[("No known drug allergies", 16, 17)],
        examination_findings=[
            ("Blood pressure 132/82", 18),
            ("Pulse 76", 18),
            ("Weight 78 kg", 18),
            ("Fasting sugar 128", 19),
            ("HbA1c 7.1", 19),
        ],
        diagnosis=[("Type 2 diabetes with hypertension", 20)],
        medications=[
            M(
                ("Metformin", 21),
                strength=("500 mg", 21),
                dose=("1 tablet", 21),
                frequency=("Twice a day after meals", 21),
                duration=("3 months", 21),
            ),
            M(
                ("Amlodipine", 22),
                strength=("5 mg", 22),
                dose=("1 tablet", 22),
                frequency=("Every morning", 22),
                duration=("3 months", 22),
            ),
        ],
        investigations=[("Kidney function test", 23), ("Urine microalbumin", 23)],
        advice=[
            ("Walk thirty minutes daily", 24),
            ("Cut down rice to once a day", 24),
            ("Check feet every day", 26),
        ],
        follow_up=("Come back after three months with reports", 26),
    )
)

B.append(
    case(
        "dev-045",
        ["long", "distraction", "fever"],
        [
            ("d", "Hello, please sit. Name and age?"),
            ("p", "Nisha Bajaj, 37."),
            (
                "p",
                "Before I forget, my son's school is asking for a fitness certificate, can you do that?",
            ),
            ("d", "Bring him on Saturday. Now tell me about you."),
            ("p", "I have fever and body pain for three days."),
            ("d", "Any rash or bleeding?"),
            ("p", "No rash."),
            ("p", "Also the parking outside is terrible, I waited twenty minutes."),
            ("d", "Sorry about that. Your temperature is 102 F and there is no rash."),
            (
                "d",
                "This is a viral fever. I will check for dengue if the fever continues beyond five days.",
            ),
            ("d", "Take paracetamol 650 mg, one tablet three times a day for three days."),
            ("d", "Plenty of fluids. Come back if the fever is not gone after three days."),
        ],
        name=("Nisha Bajaj", 2),
        age=(37, 2),
        chief_complaints=[("Fever", 5), ("Body pain", 5)],
        duration=("3 days", 5),
        examination_findings=[("Temperature 102 F", 9), ("No rash", 9)],
        diagnosis=[("Viral fever", 10)],
        medications=[
            M(
                ("Paracetamol", 11),
                strength=("650 mg", 11),
                dose=("1 tablet", 11),
                frequency=("Three times a day", 11),
                duration=("3 days", 11),
            )
        ],
        advice=[("Plenty of fluids", 12)],
        follow_up=("Come back if the fever is not gone after three days", 12),
    )
)

# ---------------------------------------------------------------- minimal / empty
B.append(
    case(
        "dev-046",
        ["minimal", "no-medication"],
        [
            ("d", "Name and age?"),
            ("p", "Varun Saxena, 30."),
            ("p", "I only need a medical certificate for office. I am fine."),
            ("d", "Your examination is normal. I will write the certificate. No medicines needed."),
        ],
        name=("Varun Saxena", 2),
        age=(30, 2),
        examination_findings=[("Examination normal", 4)],
    )
)

B.append(
    case(
        "dev-047",
        ["minimal", "empty-content"],
        [
            ("d", "Hello."),
            ("p", "Hello doctor."),
            ("d", "Please wait outside, I will call you in a minute."),
        ],
    )
)

B.append(
    case(
        "dev-048",
        ["minimal", "single-line"],
        [
            ("d", "Take paracetamol 500 mg, one tablet three times a day for two days."),
        ],
        medications=[
            M(
                ("Paracetamol", 1),
                strength=("500 mg", 1),
                dose=("1 tablet", 1),
                frequency=("Three times a day", 1),
                duration=("2 days", 1),
            )
        ],
    )
)


def write(name: str, cases: list[dict]) -> None:
    header = (
        "# DRAFT, agent-written: needs clinical review by the team's healthcare member. "
        "Synthetic data only, no real patients.\n"
    )
    path = OUT / name
    path.write_text(header + "\n".join(json.dumps(c) for c in cases) + "\n")
    print(f"wrote {len(cases)} cases to {path}")


if __name__ == "__main__":
    write("agent_cases_a.jsonl", A)
    write("agent_cases_b.jsonl", B)
