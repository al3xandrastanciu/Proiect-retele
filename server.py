import socket
import threading
import json
from storage_manager import StorageManager

class MessageServer:
    def __init__(self, host='0.0.0.0', port=5000, name="Server1", local_recipients=None):
        self.host = host
        self.port = port
        self.name = name
        self.local_recipients = local_recipients or []
        self.storage = StorageManager(base_dir=f"data_{self.name}")
        
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    def start(self):
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        print(f"[*] {self.name} started on {self.host}:{self.port}")
        print(f"[*] Local recipients: {self.local_recipients}")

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
            else:
                self.send_response(sock, {"status": "error", "message": f"Type {msg_type} not handled in Member 1 scope"})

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
            print(f"[*] Recipient {recipient} NOT local. Routing needed (Scope for Member 2).")

    def send_response(self, sock, response):
        try:
            sock.send(json.dumps(response).encode('utf-8'))
        except Exception as e:
            print(f"[Error] Sending response: {e}")

if __name__ == "__main__":
    import sys
    
    # Simple setup: python server.py <name> <port>
    server_name = sys.argv[1] if len(sys.argv) > 1 else "ServerAlpha"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
    
    # Assign some local recipients for testing
    recipients = ["alice", "bob"] if "Alpha" in server_name else ["charlie"]
    
    server = MessageServer(port=port, name=server_name, local_recipients=recipients)
    server.start()
