# Distributed Message Routing System

A Python-based distributed messaging system that simulates inter-server message routing over TCP, with Docker support for running multiple server instances simultaneously.

## Overview

This project implements a network of message servers that can deliver messages to local users or route them across the network to other servers. It was developed as a Computer Networks assignment, split across two members:

- **Member 1** — Local message delivery (TCP socket server, client, storage)
- **Member 2** — Inter-server routing, loop prevention, error handling, and Dockerization

---

## Architecture

```
Client
  │
  ▼
Server Alpha  ◄──►  Server Beta
  (alice, bob)         (charlie)
      │                    │
      └──── Server Gamma ──┘
               (diana)
```

All servers share the same codebase. Each instance is configured via environment variables (in Docker) or command-line arguments (locally).

---

## Project Structure

```
Proiect-retele/
├── server.py            # Main server — handles all message types
├── client.py            # Client — sends messages to a server
├── storage_manager.py   # Saves delivered messages to disk as JSON
├── test_errors.py       # Manual error-handling test script
├── Dockerfile           # Docker image definition
├── docker-compose.yml   # Multi-server Docker environment (3 instances)
└── data_ServerAlpha/    # Message storage directory (auto-created)
```

---

## Message Protocol

All communication uses **JSON over TCP**. Three message types are supported:

| Type | Direction | Description |
|---|---|---|
| `CLIENT_MSG` | Client → Server | A user sends a message to a recipient |
| `SERVER_QUERY` | Server → Server | Ask a neighbor: *"Do you have this recipient?"* |
| `SERVER_ROUTE` | Server → Server | Forward a message for delivery |

### CLIENT_MSG format
```json
{
  "type": "CLIENT_MSG",
  "sender": "alice",
  "recipient": "charlie",
  "subject": "Hello",
  "body": "How are you?",
  "hops": 5,
  "visited": []
}
```

---

## Routing Algorithm

When a recipient is not local, the server runs the following algorithm:

1. **TTL check** — if `hops == 0`, drop the message
2. **Loop prevention** — if this server is already in `visited`, skip
3. Add current server to `visited`, decrement `hops`
4. For each neighbor **not already visited**:
   - Send `SERVER_QUERY` → check if neighbor has the recipient
   - If `"found"` → send `SERVER_ROUTE` → confirm delivery
5. If no neighbor delivers → log a warning and give up

---

## Running Locally (without Docker)

Open **3 separate terminals** in the project folder.

**Terminal 1 — Server Alpha** (local: alice, bob):
```bash
python server.py ServerAlpha 5000 localhost:5001,localhost:5002
```

**Terminal 2 — Server Beta** (local: charlie):
```bash
python server.py ServerBeta 5001 localhost:5000,localhost:5002
```

**Terminal 3 — Server Gamma** (local: diana):
```bash
python server.py ServerGamma 5002 localhost:5000,localhost:5001
```

### Sending messages
```bash
# Local delivery (alice is on Alpha)
python client.py 5000 alice "Hello" "Local message"

# Routed delivery (charlie is on Beta)
python client.py 5000 charlie "Hello" "Routed message"

# Non-existent recipient
python client.py 5000 nobody "Hello" "This will fail"
```

### Testing error handling
```bash
python test_errors.py
```

---

## Running with Docker

> Requires [Docker Desktop](https://www.docker.com/products/docker-desktop) to be installed and running.

**Start all 3 servers:**
```bash
docker-compose up --build
```

**Send messages** (from another terminal):
```bash
# Local delivery on Alpha
python client.py 5000 alice "Docker Test" "Local message"

# Routed to Beta (charlie)
python client.py 5000 charlie "Docker Test" "Routed to Beta"

# Routed to Gamma (diana)
python client.py 5000 diana "Docker Test" "Routed to Gamma"
```

**Check saved messages inside a container:**
```bash
docker exec server_beta find /app/data_ServerBeta -name "*.json"
```

**Test server offline scenario:**
```bash
docker-compose stop server_beta
python client.py 5000 charlie "Test" "Beta is down"
# Expected: [Warning] Neighbor server_beta:5001 unreachable
```

**Stop all servers:**
```bash
docker-compose down
```

---

## Docker Configuration

Each server is configured entirely via environment variables:

| Variable | Example | Description |
|---|---|---|
| `SERVER_NAME` | `ServerAlpha` | Name of the server instance |
| `SERVER_PORT` | `5000` | TCP port to listen on |
| `LOCAL_RECIPIENTS` | `alice,bob` | Comma-separated local users |
| `NEIGHBORS` | `server_beta:5001` | Comma-separated neighbor addresses |
| `PYTHONUNBUFFERED` | `1` | Ensures logs appear in real time |

---

## Server Topology (Docker)

| Server | Port | Local Users | Neighbors |
|---|---|---|---|
| `server_alpha` | 5000 | alice, bob | beta:5001, gamma:5002 |
| `server_beta` | 5001 | charlie | alpha:5000, gamma:5002 |
| `server_gamma` | 5002 | diana | alpha:5000, beta:5001 |

---

## Error Handling

| Situation | Behavior |
|---|---|
| Malformed JSON | Returns `{"status": "error", "message": "Invalid JSON format"}` |
| Missing `type` field | Returns `{"status": "error", "message": "Missing 'type' field"}` |
| Missing required fields | Returns `{"status": "error", "message": "Missing required field: '...'"}` |
| Neighbor unreachable | Logs a warning, skips to next neighbor |
| TTL expired (`hops == 0`) | Drops message, logs warning |
| Recipient not found anywhere | Logs warning, responds with error |

---

## Message Storage

Delivered messages are saved as JSON files on disk:

```
data_<ServerName>/
└── <recipient>/
    └── <YYYYMMDD_HHMMSS_microseconds>.json
```

Example: `data_ServerAlpha/alice/20260428_172008_230198.json`
