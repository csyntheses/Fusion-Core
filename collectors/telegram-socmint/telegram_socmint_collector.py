import os
import re
import json
import asyncio
from telethon import TelegramClient, events
from pycti import OpenCTIApiClient

# --- Configuration Loader ---
CONFIG_PATH = os.path.join(os.path.dirname(__file__), '../config/config.json')

def load_config():
    if not os.path.exists(CONFIG_PATH):
        raise FileNotFoundError(
            f"Configuration file not found at {CONFIG_PATH}. "
            "Please copy 'config/config.example.json' to 'config/config.json' and fill in your credentials."
        )
    with open(CONFIG_PATH, 'r') as f:
        return json.load(f)

config = load_config()

TELEGRAM_API_ID = config['telegram']['api_id']
TELEGRAM_API_HASH = config['telegram']['api_hash']
CHANNELS_TO_MONITOR = config['telegram']['channels']

OPENCTI_URL = config['opencti']['url']
OPENCTI_TOKEN = config['opencti']['token']

IP_REGEX = r'\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b'

# Initialize Clients
telegram_client = TelegramClient('socmint_session', TELEGRAM_API_ID, TELEGRAM_API_HASH)
opencti_client = OpenCTIApiClient(OPENCTI_URL, OPENCTI_TOKEN)


@telegram_client.on(events.NewMessage())
async def handle_new_message(event):
    """Listens for incoming Telegram messages, parses IPv4 indicators, and ingests them into OpenCTI."""
    try:
        chat = await event.get_chat()
        chat_title = getattr(chat, 'title', '') or getattr(chat, 'username', '') or ''
        
        # Verify message originates from monitored channels
        if not any(monitored.lower() in chat_title.lower() for monitored in CHANNELS_TO_MONITOR):
            return

        message_text = event.message.text or ""
        found_ips = re.findall(IP_REGEX, message_text)
        
        # Filter non-routable / local loopback addresses
        found_ips = [ip for ip in found_ips if not ip.startswith("127.") and ip != "0.0.0.0"]

        for ip in found_ips:
            print(f"\n[+] SOCMINT Hit in Channel ({chat_title}): Extracted IP {ip}")
            
            tags = ["SOCMINT", "Telegram", "Threat-Intel"]

            # Ingest STIX 2.1 IPv4 Indicator into OpenCTI
            indicator = opencti_client.indicator.create(
                name=ip,
                description=f"SOCMINT Intel captured from Telegram Channel: '{chat_title}'. Message Snippet: '{message_text[:200]}'",
                pattern_type="stix",
                pattern=f"[ipv4-addr:value = '{ip}']",
                x_opencti_main_observable_type="IPv4-Addr",
                confidence=85,
                objectLabel=tags,
                update=True
            )

            # Fallback label assignment for existing/deduplicated objects
            if indicator and "id" in indicator:
                for tag in tags:
                    try:
                        opencti_client.stix_domain_object.add_label(
                            id=indicator["id"],
                            label_name=tag
                        )
                    except Exception:
                        pass
                print(f"[✓] Successfully ingested into OpenCTI. Indicator ID: {indicator['id']}")

    except Exception as e:
        print(f"[!] Error processing message event: {e}")


async def main():
    print("[*] Initializing Telegram SOCMINT Collector...")
    await telegram_client.start()
    print("[✓] Connected to MTProto protocol. Listening for active events...\n")
    await telegram_client.run_until_disconnected()


if __name__ == '__main__':
    asyncio.run(main())