 <a id="readme-top"></a>

<!-- ===================================================== -->
<!--                         HEADER                        -->
<!-- ===================================================== -->

<div align="center">

  <img src="docs/images/logo.png" alt="Kora Logo" width="120">

  <h1>🥗 Kora</h1>

  <p>
    <strong>Nutrition Management and Tracking Platform</strong>
  </p>

  <p>
    A microservices-based platform for nutrition management and tracking.<br>
    It allows users to register ingredients, access nutritional information, define goals,<br>
    and leverage artificial intelligence for food analysis and identification.
  </p>

  <p>
    🚧 <strong>Academic project under active development</strong> 🚧
  </p>

</div>

<br>

<!-- ===================================================== -->
<!--                         BADGES                        -->
<!-- ===================================================== -->

<div align="center">

![Status](https://img.shields.io/badge/Status-In%20Development-orange?style=for-the-badge)
![Academic](https://img.shields.io/badge/Project-Academic-blue?style=for-the-badge)
![Architecture](https://img.shields.io/badge/Architecture-Microservices-purple?style=for-the-badge)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github)

</div>

<br>

---

## 📑 Table of Contents

<details>
  <summary>View contents</summary>

1. [🥗 About Kora](#-about-kora)
2. [🎯 Objective](#-objective)
3. [✨ Features](#-features)
4. [🏗️ Architecture](#️-architecture)
5. [🛠️ Technologies](#️-technologies)
6. [📁 Project Structure](#-project-structure)
7. [🚀 Installation & Containerization](#-installation--containerization)
8. [👥 Team](#-team)
9. [📊 Project Status & Versions](#-project-status--versions)
10. [🗺️ Roadmap](#️-roadmap)
11. [📚 Documentation](#-documentation)
12. [🤝 Workflow](#-workflow)
13. [📌 Notes](#-notes)

</details>

---

## 🥗 About Kora

**Kora** is a platform designed to manage and track information related to food and nutrition.

Unlike applications focused exclusively on recording consumed meals, Kora allows users to:

- Register **ingredients before cooking**.
- Access a **food catalog** with nutritional information.
- Define and track **nutritional goals**.
- Use **artificial intelligence** for image-based food identification and recommendations.

The system is built using a **microservices architecture** (the project's official and fixed architectural decision), which separates responsibilities and allows the platform to evolve across different versions without changing its overall structure.

> 💡 **Kora** combines web development, databases, APIs, microservices, Redis, Docker, and artificial intelligence in a single academic project.

---

## 🎯 Objective

To develop a platform that centralizes tools related to food and nutrition, allowing users to maintain an organized record of their eating habits.

The project integrates:

- 🥗 Nutritional information about food.
- 🍽️ Food consumption and ingredient logging.
- 📋 User profile and nutritional goal management.
- 📊 Nutritional tracking and history.
- 🤖 AI-powered analysis and identification (ML + LLM).
- 🌐 Access through a web application.

---

## ✨ Features

### 🥗 Food Information

- Food catalog browsing and management.
- Access to detailed nutritional information.

### 🍽️ Meal / Ingredient Logging

- Logging consumed foods or ingredients intended for future use.
- Meal organization and consumption history.

### 📋 Nutritional Profile & Goals

- User nutritional profile configuration.
- Goal definition and tracking.

### 🤖 Artificial Intelligence

- Image-based food identification using Machine Learning.
- Language model (LLM) processing for recommendations and analysis.
- Encapsulated integration within a dedicated microservice.

### 📊 Tracking

- Nutritional information visualization.
- Activity history and AI results.
- Goal tracking.

---

## 🏗️ Architecture

Kora uses a **microservices-based architecture** (an official and established decision maintained by the development team).

### Main Components

| Component | Responsibility |
|---|---|
| **Frontend** | User interface (HTML/CSS/JS) |
| **API Gateway** | Single entry point to the backend (Django + DRF) |
| **svc-identity** | User management, registration, login, JWT, roles, and permissions |
| **svc-business** | Nutritional domain: profiles, catalog, consumption, calculations, and goals |
| **svc-unstructured-data** | Flexible data, logs, histories, and AI results (MongoDB) |
| **svc-ai** | Integration with ML and LLM models (FastAPI) |
| **PostgreSQL** | Two independent databases (identity and business) |
| **MongoDB** | Unstructured data storage |
| **Redis** | Asynchronous communication (business ↔ AI) |
| **External Models** | LLM (e.g., Groq) and Machine Learning models |

### General Flow

```text
User ↔ Frontend ↔ API Gateway
                       ├── svc-identity  ↔ PostgreSQL (identity)
                       └── svc-business  ↔ PostgreSQL (business)
                               ↕
                     svc-unstructured-data ↔ MongoDB
                               ↕
                          svc-ai ↔ Redis ↔ svc-business
                               ↕
                      External ML / LLM Models
```

- The **Frontend never communicates directly** with microservices or databases.
- All backend requests go through the **API Gateway**.
- Redis is used for asynchronous communication (especially starting with Version 3).
- The logical architecture **remains unchanged** across all four versions; only the implementation level, security, resilience, and deployment evolve.

> 📐 The official architecture diagram (exported from Figma) must be placed in `docs/images/architecture.png`.

---

## 🛠️ Technologies

### Frontend

![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=for-the-badge&logo=css3&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)

### Backend / API Gateway & Microservices

![Django](https://img.shields.io/badge/Django-092E20?style=for-the-badge&logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/Django%20REST-Framework-red?style=for-the-badge)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![JWT](https://img.shields.io/badge/JWT-000000?style=for-the-badge&logo=jsonwebtokens&logoColor=white)

### Databases & Messaging

![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white)

### Artificial Intelligence

![Groq](https://img.shields.io/badge/Groq-LLM-orange?style=for-the-badge)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white)

### Infrastructure & DevOps

![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Git](https://img.shields.io/badge/Git-F05032?style=for-the-badge&logo=git&logoColor=white)
![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github)

> Future versions are expected to include deployment on **Google Cloud** (Cloud Run, Cloud SQL, Artifact Registry, Secret Manager, and CI/CD).

---

## 📁 Project Structure

```text
Kora/
│
├── api-gateway/                 # API Gateway (Django + DRF)
├── svc-identity/                # Identity microservice + JWT + RBAC
├── svc-business/                # Nutritional domain microservice
├── svc-unstructured-data/       # Unstructured data (MongoDB)
├── svc-ai/                      # AI microservice (FastAPI + worker)
│
├── frontend/                    # Web application (HTML/CSS/JS)
│
├── docker/
│   └── postgres/                # Database initialization scripts
│
├── docs/
│   ├── images/                  # Logo + architecture diagram (Figma)
│   ├── api/                     # API documentation
│   ├── architecture/            # Architecture decisions and notes
│   ├── microservices/           # Microservice-specific documentation
│   ├── security/                # Security configuration and secrets
│   └── user-stories/            # User stories
│
├── docker-compose.yml           # Complete local environment
└── README.md
```

---

## 🚀 Installation & Containerization

Kora runs locally using **Docker Compose**. The environment includes the Frontend, API Gateway, all four microservices, PostgreSQL, MongoDB, and Redis.

### Requirements

- Docker Desktop (Windows) or Docker Engine (Linux).
- Docker Compose v2.
- Git.

### Configuration

The AI microservice requires a `svc-ai/.env` file (which must not be uploaded to the repository). Configure the required environment variables (for example, the Groq API key).

**Never commit secrets.**

### Start the Environment

```bash
docker compose config
docker compose up --build -d
```

### Services and Ports (Local Reference)

| Service | Local Address |
|---|---|
| Frontend | http://localhost:5500 |
| API Gateway | http://localhost:8000 |
| Identity Service | http://localhost:8001 |
| Business Service | http://localhost:8002 |
| Unstructured Data Service | http://localhost:8003 |
| AI Service | http://localhost:8004 |
| PostgreSQL | localhost:5432 |
| MongoDB | localhost:27017 |
| Redis | localhost:6379 |

### Databases

- PostgreSQL: `kora_identity` and `kora_business` (initialized through scripts in `docker/postgres/`).
- MongoDB: `kora_unstructured` database (unstructured data service).

### Useful Commands

```bash
docker compose ps
docker compose logs --tail=50
docker compose logs -f
docker compose down
docker compose down -v          # Deletes volumes (WARNING: all stored data is removed!)
docker compose up --build -d <service>
```

Each microservice has its own `Dockerfile`. The environment is reproducible and is expected to evolve toward deployment on Google Cloud Run in Version 4.

---

## 👥 Team

Kora is collaboratively developed as an **academic project**.

| 👤 Member | 💻 GitHub | 🧩 Role |
|---|---|---|
| **Alondra López** | [@Alondralopez](https://github.com/Alondralopez) | Development |
| **Daniel Gomez** | [@gomez-d](https://github.com/gomez-d) | Development / SM |
| **Maritza Santibáñez** | [@Santibanez-22420423](https://github.com/Santibanez-22420423) | Development |

**Product Owners:** Alondra, Maritza, and Daniel  
**Scrum Master:** Daniel  
**Institution:** Instituto Tecnológico de México – Campus Jiquilpan

---

## 📊 Project Status & Versions

The logical architecture remains fixed. What changes is the implementation level:

| Version | Main Focus |
|---|---|
| **V1** | Functional microservices, PostgreSQL, MongoDB, synchronous AI, Docker Compose |
| **V2** | JWT, roles, permissions, consolidated API Gateway, security |
| **V3** | Redis, events, workers, asynchronous AI, resilience |
| **V4** | Google Cloud deployment (Cloud Run, Cloud SQL, etc.), CI/CD, and E2E testing |

### Current Status (Summary)

- [x] Official architecture definition.
- [x] Repository organization and Docker Compose.
- [x] API Gateway and base microservices.
- [x] Identity (JWT / RBAC under development).
- [x] Nutritional domain (profile, catalog, consumption, goals).
- [x] Unstructured data and activity events.
- [x] AI integration (FastAPI + worker + Redis).
- [x] Functional web frontend.
- [ ] Security hardening and production deployment (V4).
- [ ] Complete end-to-end testing and CI/CD.

---

## 🗺️ Roadmap

The roadmap is organized into weekly sprints aligned with the project's four versions (academic period: September 24, 2026 – December 7, 2026).

- **V1 – V2**: Functional foundation + authentication and authorization.
- **V3**: Asynchronous communication and event-driven AI.
- **V4**: Cloud deployment, automation, and final stabilization.

The permanent Product Backlog epics cover: Platform/API Gateway, Identity, Nutritional Profile, Catalog, Consumption/Tracking, Unstructured Data, Artificial Intelligence, Frontend, Asynchronous Communication, and Quality/Documentation/Deployment.

---

## 📚 Documentation

Technical and academic documentation is available in:

```text
docs/
```

It includes, among other resources:

- Architecture and integrations (Redis, image storage, etc.).
- APIs (Identity, Nutritional, Gateway Security, etc.).
- Microservices (AI requirements, nutritional profiles, event catalog, etc.).
- Security and secrets management.
- User stories.

---

## 🤝 Workflow

Feature-specific and bug-fix branches are used:

```text
main
│
├── feature/
│   ├── feature/nutrition
│   ├── feature/auth
│   └── feature/ai
│
├── fix/
│
└── docs/
```

Changes are integrated into `main` after review.

---

## 📌 Notes

- The **microservices architecture is official and fixed**. It must not be redesigned or replaced unless explicitly requested by the team.
- Implementation decisions (endpoint details, serializers, specific Redis mechanisms, LLM provider, etc.) are progressively resolved **within** the boundaries of this architecture.
- Kora is an academic project. Its features, specific technologies, and maturity level evolve with each version.

---

<div align="center">

### 🥗 Kora

**Technology for a more organized approach to nutrition.**

🚧 **Project under development** 🚧

<br>

⭐ If you find this project interesting, give the repository a star!

<br>

<a href="#readme-top">⬆️ Back to Top</a>

</div>