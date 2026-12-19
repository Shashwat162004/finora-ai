# FINORA 19 | Local Docker Desktop

Use Linux containers. Extract compose.yaml, finora_docker.py and deploy/ beside finora_web.py in the existing FINORA project with its generated CSV and report files. Keep the original .env private. No host database password is needed.

Run from the project root in the active Python environment. The helper only needs the Python standard library and Docker Compose.

- python finora_docker.py builds and starts the demo. Wait until web is healthy.
- python finora_docker.py status lists services. A seed exit code of 0 means the import succeeded.
- Visit http://127.0.0.1:8019/app and create a new account. Windows accounts stay separate.
- python finora_docker.py analyst prompts for the registered Docker username. Sign out and sign back in.
- python finora_docker.py logs shows recent web and seed logs. Keep private values out of screenshots.
- python finora_docker.py stop removes containers and retains named volumes. Start again with python finora_docker.py.

PostgreSQL 17 data and local accounts use separate Docker volumes. Keep the generated files under your home directory in .finora/docker19 private and intact. These are the credentials for the container database. Only the web port is published on IPv4 loopback. Reports are read-only host snapshots. The seed job expects the same 5,000 customers and 99,000 transactions. It refuses conflicting rows. The application uses local Copilot mode by default. No Groq key is copied.

For this module use the Dockerfile in deploy/ with the supplied Compose setup. The build adapts only the PostgreSQL host in the image copies. The local single-process authentication design is for demo use. This is not a public cloud deployment.
