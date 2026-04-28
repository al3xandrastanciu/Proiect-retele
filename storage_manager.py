import os
import json
from datetime import datetime

class StorageManager:
    def __init__(self, base_dir="data"):
        self.base_dir = base_dir
        if not os.path.exists(self.base_dir):
            os.makedirs(self.base_dir)

    def save_message(self, recipient, message_data):
        """
        Saves a message to the local directory of the recipient.
        Format: data/<recipient>/<timestamp>.json
        """
        # Create recipient directory if it doesn't exist
        recipient_dir = os.path.join(self.base_dir, recipient)
        if not os.path.exists(recipient_dir):
            os.makedirs(recipient_dir)

        # Generate filename based on timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{timestamp}.json"
        filepath = os.path.join(recipient_dir, filename)

        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(message_data, f, indent=4)
            print(f"[Storage] Message saved for {recipient} at {filepath}")
            return True
        except Exception as e:
            print(f"[Error] Failed to save message: {e}")
            return False

    def recipient_exists(self, recipient, local_recipients):
        """Checks if the recipient is in the local list."""
        return recipient in local_recipients
