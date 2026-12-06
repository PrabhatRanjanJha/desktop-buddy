import os


cloud_allowed = os.environ.get("BUDDY_CLOUD_ALLOWED", "0") == "1"
