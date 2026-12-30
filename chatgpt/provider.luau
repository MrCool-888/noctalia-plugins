-- Only the explicit Ask action publishes a question to the hidden WebKit session.
local root = noctalia.getenv("XDG_RUNTIME_DIR") .. "/noctalia-chatgpt"
local helper = noctalia.pluginDir() .. "/webchat.py"
local current, session, status = "", nil, nil
local submitted, ready = false, false

local function stop()
    if session then
        noctalia.removeFile(session)
        noctalia.removeFile(session .. ".send")
        noctalia.removeFile(session .. ".part")
    end
    session, status, submitted, ready = nil, nil, false, false
end

local function render()
    local text = noctalia.string.trim(current)
    local rows = {}
    if status then
        rows[1] = {id = submitted and "waiting" or "back", title = status.title, subtitle = status.detail, glyph = status.icon or "brand-openai", score = 100}
    else
        local state = ready and " · Ready" or (session and " · Loading…" or "")
        rows[1] = {id = text == "" and "hint" or "ask", title = "Ask ChatGPT" .. state,
            subtitle = text == "" and "Type a question and press Enter · Free when signed out" or text,
            glyph = text == "" and "brand-openai" or "send", score = 100}
    end
    if not submitted then
        rows[2] = {id = "setup", title = "Sign in or change model", subtitle = "Optional · Choose GPT-6.2 Sol and Instant in ChatGPT", glyph = "adjustments", score = 1}
    end
    launcher.setResults(current, rows)
end

local function quote(path)
    return "'" .. path:gsub("'", "'\\''") .. "'"
end

local function prepare()
    if session and noctalia.fileExists(session) then return true end
    stop()
    local path = root .. "/ask-" .. string.format("%.0f", noctalia.nowMs())
    if not noctalia.mkdirAll(root) or not noctalia.writeFile(path, "") then
        status = {title = "Could not start ChatGPT", detail = "Check the runtime directory."}
        return false
    end
    session = path
    -- runStream takes a shell string. The only arguments are local file paths.
    local cmd = "exec python3 " .. quote(helper) .. " " .. quote(path)
    if not noctalia.runStream(cmd, function(line)
        if session ~= path then return end
        local ok, value = pcall(noctalia.json.decode, line)
        if not ok or type(value) ~= "table" or not value.title then return end
        if value.finished then
            stop()
            if value.title ~= "Ask ChatGPT" then status = value end
        elseif value.ready then
            ready = true
        elseif submitted then
            status = value
        else
            return
        end
        render()
    end) then
        stop()
        status = {title = "Could not launch ChatGPT", detail = "Press Enter to go back."}
        return false
    end
    return true
end

local function ask(text)
    if not prepare() then return end
    -- Atomic publication keeps the helper from picking up a partial question.
    if not noctalia.writeFile(session .. ".part", text)
        or not noctalia.renameFile(session .. ".part", session .. ".send") then
        stop()
        status = {title = "Could not send your question", detail = "Check the runtime directory."}
        return
    end
    submitted = true
    status = {title = ready and "Sending to ChatGPT…" or "Connecting to ChatGPT…",
              detail = "Escape to close", icon = "loader"}
end

function onQuery(query)
    if (submitted and query ~= current) or (session and not noctalia.fileExists(session)) then
        stop()
    end
    current = query
    if not session and not status then prepare() end
    render()
end

function onActivate(id)
    if id == "setup" then
        stop()
        noctalia.runAsync({"python3", helper, "--setup"})
        return
    end
    launcher.setQuery(current)
    if id == "ask" and not submitted and noctalia.string.trim(current) ~= "" then
        ask(noctalia.string.trim(current))
    elseif id == "back" then
        stop()
    end
    render()
end

function onExit()
    stop()
end
