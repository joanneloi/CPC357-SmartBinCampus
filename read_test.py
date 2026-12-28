import requests
from getpass import getpass

channel = input("Channel ID: ")
key = getpass("Read API key: ")
r = requests.get(f"https://api.thingspeak.com/channels/{channel}/feeds.json",
                 params={"api_key": key, "results": 5}, timeout=10)
r.raise_for_status()
for f in r.json()["feeds"]:
    print(f["created_at"], f["field1"], f["field2"], f["field3"])
