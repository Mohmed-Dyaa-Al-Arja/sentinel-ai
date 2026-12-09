Sentinel AI - Phase 4 / Step 2: System Assistant UI

This patch adds a dedicated authenticated System Assistant screen at /assistant.
It uses the Step 1 conversation API:
- List System Assistant conversations
- Create a conversation
- Load saved messages
- Send a message and persist the reply
- Delete a conversation

It updates the typed frontend API client, adds the route and navigation label.
It does not implement streaming or Security Analyst UI; those are later steps.

Apply from D:\sentinel-ai after extracting this ZIP into the project root, preserving folder paths:
  docker compose build frontend
  docker compose up -d frontend
  docker compose ps
  docker compose logs frontend --tail 60

Then open http://localhost:3000/assistant

Prerequisite: Phase 4 Step 1 backend patch must already be applied and migration 0006 must be current.
