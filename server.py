import socket
import threading
import json
from storage_manager import StorageManager

class MessageServer:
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

            request = json.loads(data)
            msg_type = request.get("type")

            if msg_type == "CLIENT_MSG":
                self.process_client_message(sock, request)
            elif msg_type == "SERVER_QUERY":
                # Another server asks: "Do you have recipient X locally?"
                self.process_server_query(sock, request)
            elif msg_type == "SERVER_ROUTE":
                # Another server asks us to deliver/forward a message
                self.process_server_route(sock, request)
            else:
                self.send_response(sock, {"status": "error", "message": f"Unknown message type: {msg_type}"})

        except Exception as e:
            print(f"[Error] Handling connection: {e}")
        finally:
            sock.close()

    def process_client_message(self, sock, request):
        recipient = request.get("recipient")
        print(f"[*] Processing message for {recipient} from client")

        # Step 1: Immediate confirmation to client (Cerinta 2.2)
        self.send_response(sock, {"status": "accepted", "message": "Message received by server"})

        # Step 2: Check if local (Cerinta 2.3)
        if self.storage.recipient_exists(recipient, self.local_recipients):
            print(f"[*] Recipient {recipient} is local. Delivering...")
            self.storage.save_message(recipient, request)
        else:
            print(f"[*] Recipient {recipient} NOT local. Starting inter-server routing...")
            # Routing logic will be implemented in Step 3
            self.route_message(request)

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
        recipient = request.get("recipient")
        print(f"[SERVER_ROUTE] Received routing request for recipient: {recipient}")

        if self.storage.recipient_exists(recipient, self.local_recipients):
            print(f"[SERVER_ROUTE] Recipient '{recipient}' is local. Delivering...")
            self.storage.save_message(recipient, request)
            self.send_response(sock, {"status": "delivered", "recipient": recipient})
        else:
            print(f"[SERVER_ROUTE] Recipient '{recipient}' NOT local. Forwarding further...")
            # Routing logic will be implemented in Step 3
            success = self.route_message(request)
            if success:
                self.send_response(sock, {"status": "routed", "recipient": recipient})
            else:
                self.send_response(sock, {"status": "error", "message": f"Could not deliver message to '{recipient}'"})

    def route_message(self, request):
        """
        Stub for the inter-server routing algorithm (BFS + TTL + Visited).
        Will be fully implemented in Step 3.
        """
        recipient = request.get("recipient")
        print(f"[ROUTING] route_message() called for '{recipient}' — routing logic not yet implemented (Step 3).")
        return False

    def send_response(self, sock, response):
        try:
            sock.send(json.dumps(response).encode('utf-8'))
        except Exception as e:
            print(f"[Error] Sending response: {e}")

if __name__ == "__main__":
    import sys

    # Usage: python server.py <name> <port> [neighbors]
    # neighbors format: "host:port,host:port"  (optional)
    # Example: python server.py ServerAlpha 5000 localhost:5001,localhost:5002
    server_name = sys.argv[1] if len(sys.argv) > 1 else "ServerAlpha"
    port        = int(sys.argv[2]) if len(sys.argv) > 2 else 5000

    # Parse neighbors from 3rd argument
    neighbors = []
    if len(sys.argv) > 3:
        for entry in sys.argv[3].split(","):
            entry = entry.strip()
            if ":" in entry:
                n_host, n_port = entry.rsplit(":", 1)
                neighbors.append({"host": n_host.strip(), "port": int(n_port.strip())})

    # Assign local recipients based on server name (for local testing)
    if "Alpha" in server_name:
        recipients = ["alice", "bob"]
    elif "Beta" in server_name:
        recipients = ["charlie"]
    elif "Gamma" in server_name:
        recipients = ["diana"]
    else:
        recipients = []

    server = MessageServer(
        port=port,
        name=server_name,
        local_recipients=recipients,
        neighbors=neighbors,
    )
    server.start()
