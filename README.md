# ResearchNest

A web-based application that helps prospective Master's and PhD students find professors, labs and papers, learn from community knowledge, and track their graduate applications.

Course project for **Master Software Design II**, Dongshin University.

**Live application:** https://researchnest-v677.onrender.com (free hosting: the first visit after a quiet period takes about a minute to wake up)

| Team member | Student ID | Main roles |
|---|---|---|
| Montasir Mahmud Rakib | 2677504 | Project manager, architect and database designer, backend developer |
| S M Mahamudul Haque | 2677527 | Systems analyst, frontend and UI developer |

## Repository structure

The repository follows the four phases of the systems development life cycle (SDLC) in Dennis, Wixom and Roth, *Systems Analysis and Design*, 8th edition (Wiley): Part 1 Planning, Part 2 Analysis, Part 3 Design and Part 4 Implementation. Each folder holds the deliverables of the matching part of the book.

```
ResearchNest/
├── planning/                  Phase 1: Planning
│   ├── System_Request.pdf
│   ├── Feasibility_Study.pdf
│   ├── Work_Plan_and_Gantt_Chart.pdf
│   ├── Staffing_Plan_and_RACI_Matrix.pdf
│   ├── Risk_Management_Plan.pdf
│   └── team-roles.md
├── analysis/                  Phase 2: Analysis (book chapters 3-5)
│   ├── srs/                   Requirements definition: Software Requirements Specification, feature list (ch. 3)
│   ├── rtm/                   Requirements Traceability Matrix, requirements coverage (ch. 3)
│   ├── use-case/              Use case diagram and use case descriptions (ch. 4)
│   ├── context-diagram/       Context diagram, the top-level data flow diagram (ch. 4)
│   └── er-diagram/            Entity relationship diagram and data model (ch. 5)
├── design/                    Phase 3: Design (book chapters 6-10)
│   ├── architecture/          Architecture design: system and deployment architecture, ADR, API, capacity, cloud-native checklist (ch. 7)
│   ├── ui-screens/            User interface design (ch. 8)
│   ├── class-diagram/         Program design: classes of the Django modules (ch. 9)
│   └── sequence/              Program design: sequence diagrams for four key flows (ch. 9)
└── implementation/            Phase 4: Implementation
    ├── code/
    │   ├── frontend/          React + TypeScript + Vite + Tailwind CSS
    │   └── backend/           Django + Django REST Framework + PostgreSQL
    └── tests/                 Test plan
```

## Planning phase

- [System Request](planning/System_Request.pdf)
- [Feasibility Study](planning/Feasibility_Study.pdf)
- [Work Plan and Gantt Chart](planning/Work_Plan_and_Gantt_Chart.pdf)
- [Staffing Plan and RACI Matrix](planning/Staffing_Plan_and_RACI_Matrix.pdf)
- [Risk Management Plan](planning/Risk_Management_Plan.pdf)

## Analysis phase

- [Software Requirements Specification (PDF)](analysis/srs/ResearchNest_SRS.pdf)
- [Requirements Traceability Matrix (PDF)](analysis/rtm/ResearchNest_RTM.pdf)
- [Feature list](analysis/srs/features-list.md)
- [Use case diagram](analysis/use-case/use-case-diagram.png) and [use case descriptions](analysis/use-case/use-case-descriptions.md)
- [Context diagram](analysis/context-diagram/context-diagram.png)
- [ER diagram](analysis/er-diagram/er-diagram.png) (generated from the final Django models, crow's foot notation) and [data model](analysis/er-diagram/schema.md)

## Design phase

| Diagram | File |
|---|---|
| Class diagram | [class-diagram.png](design/class-diagram/class-diagram.png) |
| Sequence diagrams | [design/sequence](design/sequence) |
| System architecture | [system-architecture.png](design/architecture/system-architecture.png) |
| Deployment architecture | [deployment-architecture.png](design/architecture/deployment-architecture.png) |

The architecture decision (modular monolith) is explained in [ADR-001](design/architecture/ADR-001-modular-monolith.md).

## Implementation phase

| Part | Technology | Setup guide |
|---|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS | [implementation/code/frontend/README.md](implementation/code/frontend/README.md) |
| Backend | Python, Django 5, Django REST Framework, PostgreSQL | [implementation/code/backend/README.md](implementation/code/backend/README.md) |
| Data source | OpenAlex API (free, open scholarly data) | |

### Quick start (Windows)

Backend, in the first terminal:

```
cd implementation\code\backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py import_openalex
python manage.py runserver
```

Frontend, in a second terminal:

```
cd implementation\code\frontend
npm install
npm run dev
```

Open http://localhost:5173. Edit `.env` with your own database password before running `migrate`. Never commit `.env`.

### Tests

```
cd implementation\code\backend
python manage.py test
```

### Deployment (cloud)

The app is deployed on Render.com (free plan) as one Docker container plus a managed PostgreSQL database:

- `Dockerfile` builds the React app, then runs it together with Django and gunicorn.
- `render.yaml` is the Render Blueprint (web service + database + environment variables).
- `implementation/code/backend/start.sh` runs database migrations, creates the first administrator, loads OpenAlex data on the first start, and starts the server.
- Render checks `/api/health` to confirm the app is running.
