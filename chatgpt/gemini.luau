local launcherProvider = require("./launcher.luau")
onQuery, onActivate, onExit = launcherProvider(
    "gemini", "Gemini", "sparkles", "Open Gemini to sign in or review site settings")
