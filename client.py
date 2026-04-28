import socket
import json
import sys

def send_message(host, port, recipient, sender, subject, body):
    msg = {
        "type": "CLIENT_MSG",
        "sender": sender,
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "hops": 5,
        "visited": []
    }

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, port))
        
        # Send message
        sock.send(json.dumps(msg).encode('utf-8'))
        
        # Get confirmation
        response = sock.recv(4096).decode('utf-8')
        print(f"[Response from Server]: {response}")
        
        sock.close()
    except Exception as e:
        print(f"[Error]: {e}")

if __name__ == "__main__":
    if len(sys.argv) < 5:
        print("Usage: python client.py <port> <recipient> <subject> <body>")
        print("Example: python client.py 5000 alice 'Hello' 'Meeting at 5'")
        sys.exit(1)

    port = int(sys.argv[1])
    target = sys.argv[2]
    subj = sys.argv[3]
    text = sys.argv[4]
    
    send_message("127.0.0.1", port, target, "test_client", subj, text)
