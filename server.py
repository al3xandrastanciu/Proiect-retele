import socket
import threading
import json
from storage_manager import StorageManager

class MessageServer:
    # Timeout (seconds) for outgoing connections to neighbor servers
    CONNECT_TIMEOUT = 2

    def __init__(self, host='0.0.0.0', port=5000, name="Server1", local_recipients=None, neighbors=None):
        self.host = host
        self.port = port
        self.name = name
        self.local_recipients = local_recipients or []
        # neighbors = list of dicts: [{"host": "...", "port": ...}, ...]
        self.neighbors = neighbors or []
        self.storage = StorageManager(base_dir=f"data_{self.name}")

        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    def start(self):
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        print(f"[*] {self.name} started on {self.host}:{self.port}")
        print(f"[*] Local recipients: {self.local_recipients}")
        print(f"[*] Neighbors: {self.neighbors}")

        try:
            while True:
                client_sock, address = self.server_socket.accept()
                print(f"[*] Accepted connection from {address}")
                client_handler = threading.Thread(
                    target=self.handle_connection,
                    args=(client_sock,)
                )
                client_handler.start()
        except KeyboardInterrupt:
            print("\n[*] Shutting down server.")
        finally:
            self.server_socket.close()

    def handle_connection(self, sock):
        try:
            data = sock.recv(4096).decode('utf-8')
            if not data:
                return

            # --- JSON parse error ---
            try:
                request = json.loads(data)
            except json.JSONDecodeError as e:
                print(f"[Error] Malformed JSON received: {e}")
                self.send_response(sock, {"status": "error", "message": "Invalid JSON format"})
                return

            msg_type = request.get("type")

            if msg_type == "CLIENT_MSG":
                self.process_client_message(sock, request)
            elif msg_type == "SERVER_QUERY":
                # Another server asks: "Do you have recipient X locally?"
                self.process_server_query(sock, request)
            elif msg_type == "SERVER_ROUTE":
                # Another server asks us to deliver/forward a message
                self.process_server_route(sock, request)
            elif msg_type is None:
                print("[Error] Message received without 'type' field.")
                self.send_response(sock, {"status": "error", "message": "Missing 'type' field"})
            else:
                self.send_response(sock, {"status": "error", "message": f"Unknown message type: {msg_type}"})

        except Exception as e:
            print(f"[Error] Handling connection: {e}")
        finally:
            sock.close()

    def process_client_message(self, sock, request):
        # --- Validate required fields ---
        error = self._validate_message(request, required_fields=["recipient", "sender", "hops"])
        if error:
            self.send_response(sock, {"status": "error", "message": error})
            return

        recipient = request.get("recipient")
        print(f"[*] Processing message for '{recipient}' from client")

        # Step 1: Immediate confirmation to client (Cerinta 2.2)
        self.send_response(sock, {"status": "accepted", "message": "Message received by server"})

        # Step 2: Check if local (Cerinta 2.3)
        if self.storage.recipient_exists(recipient, self.local_recipients):
            print(f"[*] Recipient '{recipient}' is local. Delivering...")
            self.storage.save_message(recipient, request)
        else:
            print(f"[*] Recipient '{recipient}' NOT local. Starting inter-server routing...")
            success = self.route_message(request)
            if not success:
                print(f"[Warning] Could not deliver message for '{recipient}': "
                      f"no neighbor found it, TTL expired, or no neighbors configured.")

    def process_server_query(self, sock, request):
        """
        Handles SERVER_QUERY: another server asks if we have a recipient locally.
        Responds with {"status": "found"} or {"status": "not_found"}.
        """
        recipient = request.get("recipient")
        print(f"[SERVER_QUERY] Asked about recipient: {recipient}")

        if self.storage.recipient_exists(recipient, self.local_recipients):
            print(f"[SERVER_QUERY] Recipient '{recipient}' found locally. Responding 'found'.")
            self.send_response(sock, {"status": "found", "recipient": recipient})
        else:
            print(f"[SERVER_QUERY] Recipient '{recipient}' NOT found locally. Responding 'not_found'.")
            self.send_response(sock, {"status": "not_found", "recipient": recipient})

    def process_server_route(self, sock, request):
        """
        Handles SERVER_ROUTE: another server sends us a message to deliver.
        If the recipient is local, we deliver it. Otherwise, we try to route further.
        """
        # --- Validate required fields ---
        error = self._validate_message(request, required_fields=["recipient", "hops"])
        if error:
            self.send_response(sock, {"status": "error", "message": error})
            return

        recipient = request.get("recipient")
        print(f"[SERVER_ROUTE] Received routing request for recipient: '{recipient}'")

        if self.storage.recipient_exists(recipient, self.local_recipients):
            print(f"[SERVER_ROUTE] Recipient '{recipient}' is local. Delivering...")
            self.storage.save_message(recipient, request)
            self.send_response(sock, {"status": "delivered", "recipient": recipient})
        else:
            print(f"[SERVER_ROUTE] Recipient '{recipient}' NOT local. Forwarding further...")
            success = self.route_message(request)
            if success:
                self.send_response(sock, {"status": "routed", "recipient": recipient})
            else:
                print(f"[Warning] SERVER_ROUTE: could not deliver message for '{recipient}'.")
                self.send_response(sock, {"status": "error", "message": f"Could not deliver message to '{recipient}'"})

    def route_message(self, request):
        """
        Inter-server routing algorithm with TTL and loop prevention.

        Steps:
          1. Check TTL (hops). If 0, drop the message.
          2. Mark this server as visited to prevent loops.
          3. Decrement hops.
          4. For each neighbor NOT already visited:
             a. Send SERVER_QUERY — ask if they have the recipient.
             b. If "found" → send SERVER_ROUTE with the full message.
             c. If delivered → return True.
          5. If no neighbor can deliver → return False.
        """
        recipient = request.get("recipient", "unknown")
        hops      = request.get("hops", 0)
        visited   = request.get("visited", [])

        print(f"[ROUTING] Routing message for '{recipient}' | hops={hops} | visited={visited}")

        # --- TTL check ---
        if hops <= 0:
            print(f"[ROUTING] TTL expired for '{recipient}'. Dropping message.")
            return False

        # --- Loop prevention: mark current server as visited ---
        if self.name in visited:
            print(f"[ROUTING] Loop detected — '{self.name}' already visited. Skipping.")
            return False

        # Mutate a local copy so we don't affect the caller's dict
        request = dict(request)
        request["visited"] = visited + [self.name]
        request["hops"]    = hops - 1

        # --- Query each neighbor ---
        for neighbor in self.neighbors:
            n_host = neighbor["host"]
            n_port = neighbor["port"]

            # Skip neighbors already visited
            if n_host in request["visited"]:
                print(f"[ROUTING] Skipping already-visited neighbor {n_host}:{n_port}")
                continue

            print(f"[ROUTING] Querying neighbor {n_host}:{n_port} for recipient '{recipient}'...")

            # Step a: SERVER_QUERY
            query_response = self._query_neighbor(n_host, n_port, recipient)
            if query_response is None:
                # Neighbor is unreachable
                continue

            if query_response.get("status") == "found":
                print(f"[ROUTING] Neighbor {n_host}:{n_port} has '{recipient}'. Sending message...")
                # Step b: SERVER_ROUTE
                delivered = self._send_route_to_neighbor(n_host, n_port, request)
                if delivered:
                    print(f"[ROUTING] Message for '{recipient}' successfully delivered via {n_host}:{n_port}.")
                    return True
                else:
                    print(f"[ROUTING] Delivery to {n_host}:{n_port} failed. Trying next neighbor.")
            else:
                print(f"[ROUTING] Neighbor {n_host}:{n_port} does not have '{recipient}'.")

        print(f"[ROUTING] No neighbor could deliver message for '{recipient}'. Giving up.")
        return False

    # ------------------------------------------------------------------ #
    #  Private helpers for outgoing connections to neighbor servers        #
    # ------------------------------------------------------------------ #

    def _query_neighbor(self, host, port, recipient):
        """
        Sends a SERVER_QUERY to a neighbor.
        Returns the parsed JSON response dict, or None if unreachable.
        """
        query = {
            "type":      "SERVER_QUERY",
            "recipient": recipient,
            "from":      self.name,
        }
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(self.CONNECT_TIMEOUT)
            sock.connect((host, port))
            sock.send(json.dumps(query).encode("utf-8"))
            data = sock.recv(4096).decode("utf-8")
            sock.close()
            return json.loads(data)
        except (ConnectionRefusedError, socket.timeout, OSError) as e:
            print(f"[Warning] Neighbor {host}:{port} unreachable during QUERY: {e}")
            return None

    def _send_route_to_neighbor(self, host, port, request):
        """
        Sends a SERVER_ROUTE message to a neighbor.
        Returns True if the neighbor confirms delivery, False otherwise.
        """
        route_msg = dict(request)
        route_msg["type"] = "SERVER_ROUTE"
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(self.CONNECT_TIMEOUT)
            sock.connect((host, port))
            sock.send(json.dumps(route_msg).encode("utf-8"))
            data = sock.recv(4096).decode("utf-8")
            sock.close()
            response = json.loads(data)
            return response.get("status") in ("delivered", "routed")
        except (ConnectionRefusedError, socket.timeout, OSError) as e:
            print(f"[Warning] Could not route to {host}:{port}: {e}")
            return False

    # ------------------------------------------------------------------ #
    #  Validation helper                                                   #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _validate_message(request, required_fields):
        """
        Checks that all required fields are present in the message dict.
        Returns an error string if validation fails, or None if OK.
        """
        for field in required_fields:
            if request.get(field) is None:
                return f"Missing required field: '{field}'"
        return None

    def send_response(self, sock, response):
        try:
            sock.send(json.dumps(response).encode('utf-8'))
        except Exception as e:
            print(f"[Error] Sending response: {e}")

if __name__ == "__main__":
    import sys
    import os

    # Configuration priority: environment variables > CLI arguments > defaults.
    # This allows the same Docker image to run as any server instance.
    #
    # Environment variables (set by docker-compose):
    #   SERVER_NAME        e.g. "ServerAlpha"
    #   SERVER_PORT        e.g. "5000"
    #   LOCAL_RECIPIENTS   e.g. "alice,bob"
    #   NEIGHBORS          e.g. "server_beta:5001,server_gamma:5002"
    #
    # CLI fallback (for local testing):
    #   python server.py <name> <port> [neighbors]

    server_name = os.environ.get("SERVER_NAME") or (sys.argv[1] if len(sys.argv) > 1 else "ServerAlpha")
    port        = int(os.environ.get("SERVER_PORT") or (sys.argv[2] if len(sys.argv) > 2 else 5000))

    # --- Helper to parse "host:port,host:port" strings ---
    def parse_neighbors(raw):
        result = []
        for entry in raw.split(","):
            entry = entry.strip()
            if ":" in entry:
                n_host, n_port = entry.rsplit(":", 1)
                result.append({"host": n_host.strip(), "port": int(n_port.strip())})
        return result

    # --- Parse LOCAL_RECIPIENTS ---
    env_recipients = os.environ.get("LOCAL_RECIPIENTS")
    if env_recipients:
        recipients = [r.strip() for r in env_recipients.split(",") if r.strip()]
    else:
        # Name-based fallback for quick local testing
        if "Alpha" in server_name:
            recipients = ["alice", "bob"]
        elif "Beta" in server_name:
            recipients = ["charlie"]
        elif "Gamma" in server_name:
            recipients = ["diana"]
        else:
            recipients = []

    # --- Parse NEIGHBORS ---
    env_neighbors = os.environ.get("NEIGHBORS")
    if env_neighbors:
        neighbors = parse_neighbors(env_neighbors)
    elif len(sys.argv) > 3:
        neighbors = parse_neighbors(sys.argv[3])
    else:
        neighbors = []

    server = MessageServer(
        port=port,
        name=server_name,
        local_recipients=recipients,
        neighbors=neighbors,
    )
    server.start()

