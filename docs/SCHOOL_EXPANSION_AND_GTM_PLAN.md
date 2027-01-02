# ScholarPath Growth & Product Expansion Plan

**Status:** Draft (Pending Discussion & Sign-off)  
**Scope:** Go-to-Market Strategy (First School Principal → Maharashtra Scale) + Technical Expansion for All Grades (Std 1–12), School Exam Studio, and Multi-Format Questions

---

## Goal Description

ScholarPath is live, hardened, and already supports B2C families and multi-tenant branded school portals (ADR-015) on top of a 4-level exam catalog (ADR-011). To win our first school principal and scale across Maharashtra schools, two barriers need to be removed:

1. **Grade & Exam-Type Lock-In:** Currently, `std_class` is hardcoded to `(5, 8)` in 2 database `CHECK` constraints (`child_profiles`, `school_batches`) and ~8 backend/frontend validators. However, **Maharashtra MSCE officially reverted state scholarship exams back to Std 4 (PSE) & Std 7 (SSE)** (with transition overlap across 4, 5, 7, 8), while schools also run Navodaya (Std 5), NMMS (Std 8), Olympiads, and regular unit tests across **Std 1–10**.
2. **School Autonomy (Custom Questions & Papers):** Principals and teachers want both ready-made scholarship mock papers *and* the freedom to create their own chapter tests, unit tests, and revision quizzes—using both their own questions and questions picked from ScholarPath's bank—with multiple question formats beyond 4-option MCQ.

---

## Part 1: Go-to-Market Strategy — From 1 Principal to 25+ Schools

> **Positioning Hook for 2026 Maharashtra:**  
> *"Maharashtra's bilingual (मराठी + English) exam portal — ready for the new **Std 4 & Std 7 MSCE Scholarship** pattern, **Std 5 & 8** transition/Navodaya/NMMS, AND **custom school unit tests for Std 1–10**."*
>
> Schools are actively looking for updated Std 4 & Std 7 digital practice material. Leading with this makes principals pay immediate attention.

### Step 1: The "Zero-Risk 30-Day Lighthouse Pilot" (First Principal)

Pitch a **Founding Partner Pilot** instead of a cold software sale so the principal looks innovative to parents and trustees with zero risk:

| What We Give the Principal (Free for 30–45 Days) | What We Ask in Return |
|---|---|
| Their **own branded portal** (`<school-slug>.domain` or `?school=<slug>`) with school logo & colors | Upload 1–2 batches (40–100 students) via CSV (takes 2 minutes) |
| **Zero-friction student login:** Roll Number + 6-digit PIN (works on parents' basic Android phones; no student email required) | Conduct **1 weekly practice test** for 4 consecutive weeks |
| **Auto-graded Marathi + English Report Cards** + Teacher Weak-Topic Radar + WhatsApp-ready Weekly Summary | Weekly teacher feedback + a **60-second Marathi/English testimonial** + **3 warm introductions** to fellow principals if satisfied |

**10-Minute Live Demo Flow for the Principal:**
1. Open the portal with **their school's real name & logo** already configured before the meeting.
2. Show a teacher assigning a bilingual test to a batch in 2 clicks.
3. Hand your phone to the principal to log in as Roll `101` + PIN and toggle **English ↔ मराठी** live on a question.
4. Submit and immediately show the **Topic-wise Weak Areas** + **Weekly Summary** ready to paste into the class WhatsApp group.

### Step 2: Built-In Viral Growth Loops (B2B → B2C & School → School)

```mermaid
flowchart LR
    P["1st School Principal\n(Founding Partner Pilot)"] --> S["Students take weekly tests\n(Roll No + PIN on parent's phone)"]
    S --> R["Branded EN/MR PDF Report Card\n+ WhatsApp Weekly Summary\n(Powered by ScholarPath + QR)"]
    R --> B2C["Parents upgrade at home\nfor extra practice papers\n(B2C Revenue)"]
    P --> HM["Taluka / District\nHeadmasters' WhatsApp Group\n(1 Case Study + 60s Video)"]
    HM --> S2["Next 5–10 Schools\n(Paid Annual License)"]
```

1. **The "Parent WhatsApp Report" Loop:** Every school report PDF / weekly summary subtly carries `"Powered by ScholarPath"` + a QR code for extra home practice papers. Parents already trust the school, making B2C acquisition cost near ₹0.
2. **The Headmasters' Network:** Principals in Maharashtra trust peer referrals from Taluka/District Headmasters' Associations far more than ads. Offer "Founding Partner" status + referral credits (e.g., free months or extra grades) for every introduced school.
3. **Scholarship & Navodaya Coaching Classes:** Parallel to schools, approach local coaching classes (Pune, Nashik, Satara, Kolhapur, Sambhajinagar, Nagpur, Thane). Coaching owners decide in one meeting (no trustee committee) and gladly pay ₹100–₹150/student to look tech-forward.
4. **Low-Cost Content Funnel:**
   - Short 45-second **Marathi YouTube Shorts / Instagram Reels**: *"इयत्ता ४थी व ७वी शिष्यवृत्ती नवीन पॅटर्न — मोफत सराव परीक्षा"* leading to 1 free mock paper → Season Pass upsell.
   - Free downloadable **MSCE Previous Year Question Paper PDFs** on the landing page for organic SEO.

### Step 3: Simple Two-Option School Pricing

| Model | Price | Best For |
|---|---|---|
| **Option A — School Annual License** | **₹99–₹149 / student / year** (e.g. ₹15,000/yr up to 150 students; ₹25,000/yr up to 300 students) | Private & Semi-English schools bundling digital practice into annual activity fees |
| **Option B — Zero-Cost School / Parent-Paid Co-Branded Pass** | **School pays ₹0** for portal + custom unit tests; parents optionally pay **₹299–₹499 / year** for ScholarPath's official Scholarship/Olympiad bank (15–20% welfare/tech fund share for school) | Zilla Parishad / Grant-in-aid schools with limited budgets |

---

## Part 2: Product & Technical Architecture

### Core Decision: Std 5 & 8 vs Std 4 & 8 vs All Grades?

> **Recommendation:** Unlock **ALL grades (Std 1–12)** in the database and validators, and control visible grades per School and Exam Category via data (`schools.enabled_grades`, default `{4,5,7,8}` expandable to `1..12`). Never hardcode grade numbers again.

### Clean 4-Dimension Exam Selection

Built directly on ScholarPath's existing ADR-011 4-level hierarchy (`exam_boards → exam_categories → exam_events → exams → sections → topics`):

```mermaid
flowchart LR
    F1["1. Source / Scope\n(All | ScholarPath Library | My School Tests)"] --> F2["2. Standard\n(Std 1 .. Std 12)"]
    F2 --> F3["3. Exam Type / Category\n(MSCE Scholarship | Navodaya | NMMS | Unit Test | Chapter Quiz | Olympiad)"]
    F3 --> F4["4. Subject / Medium\n(Maths | English | Marathi | Intelligence | Science | Bilingual)"]
    F4 --> RES["Matching Exam Papers\n(Start / Assign to Batch / Preview)"]
```

### School Exam Studio (Tenant-Private Custom Tests)

Built inside the School Portal (`/school/exams`) with **three teacher-friendly authoring paths**:

1. **Quick Custom Test Creator:** Create a private school exam (`school_id = current_school.id`, `visibility = 'school'`) with Title (EN/MR), Standard (1–12), Category, Subjects/Sections, Duration, Marks/question, and optional Negative Marking. Add questions via a visual EN/MR form with image upload (adapting `frontend/src/modules/admin/components/QuestionCreatorForm.jsx`).
2. **"Pick & Mix" Blueprint Builder:** Teacher selects *"25 Maths + Intelligence questions for Std 4"* from ScholarPath's verified question bank by Standard + Subject + Topic + Difficulty and generates a private school quiz in under 60 seconds without typing.
3. **Excel/CSV Question Import:** 1-click downloadable CSV/Excel question template with validation preview and error reporting.

### Extensible Multi-Format Question Engine

Already supported today: Single-choice MCQ (`mcq_single`), Multi-select MCQ (`mcq_multi`), Text/Image/Bilingual/Marathi-only stems, and Shared Contexts (passages, poems, diagrams, tables, charts).

Planned additions via `questions.answer_mode`, secret `questions.answer_config JSONB` (excluded from `v_exam_questions` per ADR-012), public `questions.prompt_config JSONB`, and `responses.response_payload JSONB`:

| `answer_mode` | Auto-Graded? | Storage Model | Best Use Case |
|---|---|---|---|
| `mcq_single` *(exists)* | Yes | `options` (4 rows) + `correct_option` | Scholarship, Navodaya, Unit Tests |
| `mcq_multi` *(exists)* | Yes | `options` (4 rows) + `correct_options[]` | MSCE "Select 2" questions |
| `true_false` *(Phase C)* | Yes | `options` (2 rows: True/False, खरे/खोटे) | Std 1–7 Science & Social Studies |
| `numeric` *(Phase C)* | Yes | `answer_config: {"value": 42.5, "tolerance": 0.01}` | Maths & Mental Maths |
| `fill_blank` *(Phase C)* | Yes | `answer_config: {"accepted": ["Pune", "पुणे"], "case_sensitive": false}` | Grammar, Vocabulary, GK |
| `match_pairs` *(Phase C)* | Yes | `answer_config: {"pairs": [...]}` + shuffled `prompt_config` | State Board textbook tests |
| `short_answer` *(Optional Phase D)* | Manual / Rubric | `responses.response_text` + teacher grading queue | Descriptive Std 6–10 exams |

---

## Part 3: Phased Technical Roadmap

### Phase A — Unlock Std 1–12 & Flexible Exam Categories
- **Migration `0013_all_grades_and_school_exams`** (`database/migration_all_grades_and_school_exams.sql` + Alembic revision):
  - Replace `CHECK (std_class IN (5, 8))` on `child_profiles` and `school_batches` with `CHECK (std_class BETWEEN 1 AND 12)`.
  - Add `schools.enabled_grades SMALLINT[] NOT NULL DEFAULT '{4,5,7,8}'`.
  - Add `exams.school_id UUID REFERENCES schools(id) ON DELETE CASCADE`, `exams.negative_marks NUMERIC(4,2) NOT NULL DEFAULT 0`, `exams.exam_kind VARCHAR(30) NOT NULL DEFAULT 'official_paper'`, `exams.created_by UUID REFERENCES user_profiles(id) ON DELETE SET NULL`, plus partial index & tenant RLS policies.
  - Seed boards/categories: MSCE (Std 4, 5, 7, 8), School Tests (Unit Test, Chapter Quiz, Term Exam), Competitive (JNVST Navodaya, NMMS, Olympiad).
- **Backend:** Update validators in `catalog/schemas.py`, `catalog/service.py` (never auto-assign school-private exams to B2C), `school/csv_import.py`, `user/child_schemas.py`, `user/schemas.py`, and `school/repository.py`.
- **Frontend:** Shared `AVAILABLE_GRADES` selector across onboarding, parent child modal, school students page, admin create-test/subscriptions; cascading Category + Standard + Source exam filters; 100% EN/MR i18n parity.

### Phase B — School Exam Studio
- **Backend (`/api/school/exams/*`):** Tenant-guarded CRUD for school-owned exams, single question add/edit, CSV template bulk import, optional bank question picker, health-checked publish, and direct batch assignment. Enforce `exam.school_id IS NULL OR exam.school_id == caller.school_id` across `catalog`, `question`, `attempt`, and `access_control`.
- **Frontend (`/school/exams`):** `SchoolExamsPage.jsx` + `SchoolExamEditorPage.jsx` with EN/MR visual form, image upload, CSV preview importer, and one-click Publish & Assign to Batch.

### Phase C — Multi-Format Question Engine
- **Migration `0014_question_formats`:** Add `answer_mode`, `answer_config`, `prompt_config`, and `responses.response_payload`; update `v_exam_questions` (strict ADR-012 exclusion of `answer_config`) and `v_exam_answers`.
- **Backend & Frontend:** Extend pure `analysis/scorer.py` for all auto-graded formats + `negative_marks`; add mobile-first bilingual input components to `QuestionCard.jsx` and review display.

---

## Open Questions for Discussion

1. **Phasing:** Ship **Phase A + Phase B** first for the principal demo, then **Phase C** right after?
2. **Pick & Mix from Question Bank:** Allow teachers to assemble custom quizzes from ScholarPath's global question bank, or start with teacher-authored questions only?
3. **Subjective / Written Answers:** Keep v1 **100% auto-graded** or also plan manual teacher grading for descriptive answers?
4. **First Principal's School Profile:** Which standards (e.g., Std 1–10, Std 4–8) and medium (Marathi / Semi-English / English) does their school teach?

---

## Verification Plan (Once Approved & Implemented)

- **Backend tests:** `PYTHONPATH=backend backend/.venv/bin/pytest backend/ -q --ignore=backend/tests/rls` (including Std 1–12 bounds, cross-school exam isolation, ADR-012 answer leak checks, and new scorer formats).
- **RLS tests:** Verify School A JWT cannot read/write School B private exams or questions.
- **Frontend tests & build:** `cd frontend && npm test -- --run && npm run build` (including `i18nParity.test.js`).
- **Playwright E2E:** Desktop Chrome + Mobile `Pixel 5` flow covering teacher custom Std 4 exam creation → batch assignment → Roll+PIN student attempt → score & report verification.
