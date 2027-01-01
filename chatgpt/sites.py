"""Fixed website choices for the launcher and its WebKit helper."""
import json
from pathlib import Path
from typing import NamedTuple


class Site(NamedTuple):
    key: str
    name: str
    url: str

    @property
    def bootstrap(self):
        if self.key == "chatgpt":
            return "globalThis.launcherTurn = 0"
        adapter = Path(__file__).with_name("websites.js").read_text()
        return "globalThis.webAssistant = " + adapter + "(" + json.dumps(self.key) + ")"

    @property
    def composer(self):
        if self.key == "chatgpt":
            return Path(__file__).with_name("composer.js").read_text()
        return "globalThis.webAssistant.compose"


CHATGPT = Site("chatgpt", "ChatGPT", "https://chatgpt.com/")
SITES = {
    "chatgpt": CHATGPT,
    "gemini": Site("gemini", "Gemini", "https://gemini.google.com/app"),
    "deepseek": Site("deepseek", "DeepSeek", "https://chat.deepseek.com/"),
}
