local launcherProvider = require("./launcher.luau")
onQuery, onActivate, onExit = launcherProvider(
    "chatgpt", "ChatGPT", "brand-openai", "Optional · Choose GPT-6.2 Sol and Instant in ChatGPT",
    "Type a question and press Enter · Free when signed out")
