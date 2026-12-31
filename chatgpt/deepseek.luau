local launcherProvider = require("./launcher.luau")
onQuery, onActivate, onExit = launcherProvider(
    "deepseek", "DeepSeek", "fish", "Sign in to DeepSeek before asking a question")
