# ScholarPath — Product & User Guide

> **Live B2C Portal:** `https://scholarpath-app.web.app`  
> **Demo School Portal:** `https://scholarpath-app.web.app/?school=demo-school`  
> **Target Exams:** Maharashtra MSCE Scholarship Examinations (5th & 8th Standard)  
> **Languages:** English & Marathi (`en` / `mr`, Hindi-ready schema)

---

## 1. What ScholarPath Is

ScholarPath is a bilingual online exam-preparation platform built for Indian students (ages 10–14) preparing for the **Maharashtra State Council of Examination (MSCE) Scholarship Examinations** (Std 5 Pre-Upper Primary & Std 8 Pre-Secondary), along with their **parents**, **teachers**, and **schools**.

### Official MSCE Exam Structure Modeled in ScholarPath

| Paper | Section I (Q1–Q25) | Section II (Q26–Q75) | Questions | Marks | Duration |
|---|---|---|---|---|---|
| **Paper I (Code 501)** | First Language (English) | Mathematics | 75 × 2 | 150 | 90 min |
| **Paper II (Code 502)** | Third Language (Marathi) | Intelligence Test | 75 × 2 | 150 | 90 min |

### Supported Question & Content Types
- **Pure text** (`text`) and **text + figure** (`text_image`)
- **Image-only figures** (`image_only`, common in Intelligence Test)
- **Shared passages / poems / tables / pictographs / Venn diagrams / figure series** (`context_text`, `context_image`)
- **Marathi-only** (`marathi_only`, e.g., Paper II Section I) and **bilingual** (`bilingual`, English + Marathi displayed together)
- **Single-select** (1 correct option) and **multi-select** ("Select Two Correct Options", official MSCE Std 8 pattern)
- **Cancelled questions** (`is_cancelled`): shown with a clear notice and automatically excluded from score denominators and time analytics

---

## 2. Two Ways ScholarPath Works (B2C Families & B2B Schools)

ScholarPath runs on a single backend and database serving two cleanly isolated experiences:

```mermaid
flowchart LR
    B2C["B2C Family Portal\n(scholarpath-app.web.app)"] --> API["ScholarPath FastAPI\n(Google Cloud Run)"]
    School["Branded School Portal\n(school.yourdomain or ?school=slug)"] --> API
    API --> DB["Supabase PostgreSQL\n+ Auth + Row-Level Security"]
    API --> Pay["Razorpay Checkout\n(B2C Season Pass)"]
    API --> Media["Media Storage\n(R2 / Cloudinary / Local)"]
```

| Capability | B2C Family Portal | Branded School Portal |
|---|---|---|
| **URL** | Root domain (`https://scholarpath-app.web.app`) | Subdomain (`<slug>.yourdomain`) or `?school=<slug>` |
| **Branding** | ScholarPath branding | Custom school name, logo, primary & secondary colors |
| **Student Login** | Parent creates up to 2 child profiles (or direct student email) | Roll number + 6-digit PIN (no student email needed) |
| **Exam Access** | Free sample paper (up to 3 attempts); paid Season Pass unlocks all papers + full analytics + PDF | Full access automatically while school is `active` or within `pilot` dates |
| **Tracking** | Parent Dashboard (child switcher, weak topics, mistakes, PDF report card) | School Admin & Teacher Dashboard (batches, assigned tests, weak topics, printable EN/MR weekly summary) |
| **Data Isolation** | Parents see only their own children | Strict tenant guard + PostgreSQL RLS — schools can never see other schools or B2C users |

---

## 3. User Roles & Permissions

Every user's role is stored in `user_profiles.role` (and school membership in `school_members` / `school_students`):

| Role | Portal | Home Route | What They Can Do |
|---|---|---|---|
| **Parent** (`parent`) | B2C | `/parent` | Manage up to 2 child profiles, start exams for children, view progress/weak topics/wrong answers, buy Season Pass, download PDF report cards |
| **B2C Student** (`student`, `school_id = NULL`) | B2C | `/dashboard` | Take available exams, resume ongoing attempts, view results |
| **School Student** (`student`, `school_id != NULL`) | School Portal | `/dashboard` | Log in with Roll Number + PIN, see **"From your teacher"** assigned tests, take all exams with full access, view full reports & PDFs |
| **School Teacher** (`teacher` + `school_members.role = 'teacher'`) | School Portal | `/school` | View batches, student progress, class/student weak topics, assign exams to batches, print EN/MR weekly summaries |
| **School Admin** (`teacher` + `school_members.role = 'school_admin'`) | School Portal | `/school` | Everything a School Teacher can do + CSV bulk student import, add/edit/deactivate students, reset student PINs & print PIN slips, add/remove teachers |
| **Independent Teacher** (`teacher`, no `school_members`) | B2C | `/teacher` | Look up B2C students by email, assign exams, view assigned B2C student progress *(strictly isolated from school students)* |
| **Exam Admin** (`exam_admin`) | B2C / Admin | `/admin` | Manage exam events, questions (create/edit/CSV/JSON/PDF import), upload images, publish/unpublish papers, view question stats |
| **Super Admin** (`super_admin`) | B2C / Admin | `/admin` | Everything an Exam Admin can do + hard-delete questions, manage system settings & subscriptions |

---

## 4. User Guides by Persona

### 4.1 Parents (B2C Family Portal)

#### Getting Started
1. Visit `https://scholarpath-app.web.app` and click **Get Started Free** (`/register`), or sign in with **Google** on `/login`.
2. Complete the **3-step onboarding wizard** (`/onboarding`):
   - **Step 1:** Full name & optional phone number
   - **Step 2:** Class (Std 5 or 8), district, and school name
   - **Step 3:** Preferred interface language (**English** or **मराठी**)
3. You land on the **Parent Dashboard** (`/parent`).

#### Creating & Managing Child Profiles
- Click **+ Add Child** in the top switcher bar to create a child profile (name, Std 5 or 8, medium, school, district).
- Each parent account supports up to **2 active child profiles**.
- Use the horizontal **Child Switcher** tabs to switch between children; stats, weak topics, charts, recent mistakes, and attempt history update immediately.
- Click a child's name or **View Full Detail** to open `/parent/children/:childId`, edit their details, or remove a profile.

#### Letting Your Child Take an Exam
1. Select the child on `/parent`, then open the **Practice Exams** / **Student Dashboard** view (`/dashboard?childId=<id>`).
2. Click **Start** on any available paper (Paper I or Paper II).
3. Review the exam instructions on `/exam/:examId/start` and click **Start Exam**.
4. After submission, results appear immediately and roll up to the Parent Dashboard.

#### Understanding the Parent Dashboard
- **Stats Overview:** Total attempts, average score, best score, and last attempt date.
- **Needs Attention (Weak Topics) & Strong Areas:** Topics automatically classified as Strong (≥ 70%), Average (50–69%), or Weak (< 50%).
- **Progress Chart:** Line chart tracking score percentage over time per paper code, with grade reference lines at 90% (Excellent), 70% (Good), and 50% (Average).
- **Recent Mistakes Card & Attempt Mistakes Drawer:**
  - *Free tier:* Shows total wrong/skipped counts with an upgrade prompt.
  - *Paid Season Pass:* Expand any submitted attempt (**Review Mistakes**) to inspect every wrong question with full options (green = correct, red = selected), topic tag, and step-by-step explanation.
- **PDF Report Card:** Open any submitted attempt's Result Page (`/attempts/:attemptId/result`) and click **Download PDF** (paid/school access).

#### Upgrading to a Season Pass (Razorpay)
1. Click **Upgrade** in the sidebar (`/upgrade`).
2. Select a plan and click **Pay with Razorpay** (UPI, cards, net banking).
3. Once verified, you are redirected to `/payment/success` with a receipt and Transaction ID, and access activates immediately across both child profiles.
4. **If verification times out after paying:** You will see **Payment Verification Pending** with your Razorpay Transaction ID and a **Retry Verification** button — **do not pay a second time**. You can also check `/payment/history` anytime.

---

### 4.2 Students (Taking an Exam)

#### Logging In
- **School students:** Open your school portal URL (e.g. `https://scholarpath-app.web.app/?school=demo-school`), stay on the **Student** tab, and enter the **Roll Number** and **6-digit PIN** from your printed login slip.
- **B2C students / parents:** Sign in at `https://scholarpath-app.web.app/login` with email/password or Google.

#### On the Student Dashboard (`/dashboard`)
- **School students** see a **"From your teacher"** card highlighting assigned papers and due dates.
- Available papers are grouped by exam event (e.g., MSCE 5th Std 2025 — Paper I & Paper II), showing your attempt count and **Start / Resume / View Result** actions.

#### Inside the Exam Interface (`/exam/:examId/attempt`)
- **Header Bar:**
  - **Autosave status:** Shows live state — `Saving...`, `Unsaved...`, `Retrying save...` (if offline/flaky network), or `✓ Saved`. Queued answers retry automatically with backoff and flush when you reconnect.
  - **Countdown Timer:** Wall-clock anchored timer (stays accurate even if a mobile browser sleeps). Turns **orange** at ≤ 5 min and **red pulsing** at ≤ 1 min. When it reaches `00:00`, pending answers flush and the exam auto-submits.
  - **Language Toggle (`EN` / `मराठी`):** Switch question display language anytime during the exam (Marathi-only sections always render in Marathi).
  - **Submit Exam:** Opens a confirmation modal, flushes any pending saves, submits, and navigates to the score summary.
- **Question Area:**
  - Passages, poems, tables, and figure contexts appear in a split panel (side-by-side on desktop; compact top panel on mobile so **Previous / Save & Next** stay visible).
  - **Multi-select questions** display a `SELECT TWO CORRECT OPTIONS` badge and allow selecting two options.
  - **Cancelled questions** show an amber notice banner with options disabled and are excluded from scoring.
  - Click **Mark for Review** to flag a question to revisit later.
- **Question Palette (right sidebar on desktop, drawer button on mobile):**
  - **Gray:** Not Visited
  - **White with border:** Visited, Not Answered
  - **Green:** Answered (supports both single-select and multi-select)
  - **Orange:** Marked for Review (unanswered)
  - **Purple:** Answered & Marked for Review
  - **Dashed strikethrough:** Cancelled question
- **Page Refresh / Network Drop Protection:** Answers autosave continuously; refreshing the page resumes your exact attempt, saved answers, and remaining time.

---

### 4.3 School Admins & Teachers (Multi-Tenant School Portal)

Open your school's branded portal (`https://<slug>.yourdomain` or `https://scholarpath-app.web.app/?school=<slug>`), switch to the **Staff** tab, and sign in with your staff email and password.

#### Onboarding Students in Bulk (School Admin — `/school/students/import`)
1. Click **Download CSV Template** (`name,std,roll_number,batch,parent_phone`).
   - `std` must be `5` or `8`.
   - `roll_number` must be unique within your school (fixed after creation because it is part of the login).
   - `batch` is auto-created if it doesn't exist (defaults to `Std 5` / `Std 8` if blank).
2. Upload the CSV to **Preview** — every row is validated before anything is created (catches duplicate roll numbers, invalid classes, or batch-class mismatches).
3. Click **Create Student Logins**.
4. **Immediately download the PIN CSV or print cut-out PIN slips!** PINs are generated once and never stored in plaintext.

#### Managing Students (School Admin — `/school/students`)
- **Add single student:** Creates login and shows a printable PIN slip immediately.
- **Edit student:** Update name, standard, batch, or parent phone.
- **Reset PIN:** Generates a fresh 6-digit PIN, clears any lockout, and opens a printable PIN slip.
- **Deactivate / Reactivate:** Temporarily blocks a student from logging in without deleting their history.

#### Managing Teachers (School Admin — `/school/staff`)
- Add teachers by name and email (new accounts receive a one-time temporary password; they can change it under **Profile → Password**).
- Remove teachers from the school anytime. Existing parent/student accounts are automatically refused to prevent role conflicts.

#### Assigning Tests & Tracking Batches (`/school` and `/school/batches/:batchId`)
1. Open any batch (e.g., `5-A`) from the School Home dashboard.
2. In **Assigned Tests**, pick an active exam and optional due date, then click **Assign to batch**.
3. Track per-student completion (submitted vs pending, score, timestamp).
   - *Note:* If new students join the batch later, click **Assign** again to include them.
4. Review **Batch Weak Topics** (last 30 days) or click any student to inspect their individual weak topics.

#### Weekly Summary Report (`/school/batches/:batchId/weekly`)
- Generates a print/PDF-ready weekly report for a batch in **English or Marathi**:
  - Active students, total attempts, average score, weakest topics across the class, top performers, and students needing attention.
- Use the browser's **Print / Save as PDF** button for clean formatted output to share with parents or school leadership.

---

### 4.4 Platform Exam Admins & Super Admins (`/admin`)

| Page | Route | Purpose |
|---|---|---|
| **Dashboard** | `/admin` | Platform KPIs (students, exams, attempts) and recent attempt activity |
| **Question Manager** | `/admin/questions` | 3 tabs: **Browse** (search, filter by type/difficulty, EN/MR toggle, expand, edit, delete), **Add Question** (single-question UI), and **Import** (JSON, CSV, or PDF Exam Importer with preview) |
| **Exam Publisher** | `/admin/publish` | View all papers, inspect paper health QA blockers (`v_paper_health`), publish/unpublish exams |
| **Create Test** | `/admin/publish/create` | Create a new exam event + Paper I & Paper II shell |
| **Image Uploader** | `/admin/images` | Upload and attach figures to questions or options |
| **Question Stats** | `/admin/stats` | Per-question accuracy, skip rate, average time, and CSV export |
| **Subscriptions** | `/admin/subscriptions` | View paid & free parents, payment history/revenue, manually grant, extend, or cancel subscriptions, configure scoped plans |
| **System Settings** | `/admin/settings` | Configure `free_tier_exam_id`, `free_tier_max_attempts`, support email, maintenance flags |

---

## 5. Access & Entitlement Rules (Free vs Paid vs School)

All exam-start, full-analysis, and PDF-download checks flow through one backend source of truth (`backend/app/shared/access_control.py`):

| User Type | Can Start Any Published Exam? | Full Topic/Time/Wrong-Answer Analysis & PDF? |
|---|---|---|
| **School Student** (`active` school or `pilot` within `pilot_start..pilot_end`) | Yes (unlimited) | Yes |
| **Paid B2C Parent** (active subscription covering that exam's scope) | Yes (for entitled board/category/class/event/exam) | Yes |
| **Free B2C Parent / Direct Student** | Only `free_tier_exam_id`, up to `free_tier_max_attempts` completed attempts | No (score, percentage & grade summary only) |
| **Inactive School / Expired Pilot** | Blocked (`403` / `401` on school portal) | Blocked |
| **Exam Admin / Super Admin** | Full access | Full access |

---

## 6. Troubleshooting & FAQ

- **A school student forgot their PIN or got locked out (5 failed attempts = 15-min lockout):**  
  School Admin → **Students** → click **Reset PIN**. This immediately clears the lockout and generates a new printable PIN slip.
- **A parent was granted premium access (or paid) but still sees "Free Plan":**  
  Check the email displayed in the parent's sidebar — premium access is tied to the exact logged-in email. Refresh the tab (the sidebar also auto-refreshes subscription status on tab focus).
- **Payment was deducted in Razorpay, but the confirmation screen errored:**  
  Do **not** pay again. Click **Retry Verification** on the **Verification Pending** page or wait 1–2 minutes for Razorpay's `payment.captured` webhook to activate the subscription automatically, then refresh `/payment/history`.
- **The browser crashed or internet dropped during an exam:**  
  Re-open the exam from `/dashboard` and click **Resume**. All synced answers and the remaining wall-clock time are restored automatically.
- **Why does the exam interface never show answers while taking a test?**  
  By design (ADR-012), active exam delivery queries a restricted DB view (`v_exam_questions`) and schema (`QuestionDeliverySchema`) that physically omit `correct_option` and explanations. Review endpoints require both attempt ownership, `status = 'submitted'`, and matching `exam_id`.
- **How do I switch back from `?school=demo-school` to the main B2C site?**  
  Visit `https://scholarpath-app.web.app/?school=` (empty `school` param) to clear the tab's school override.
