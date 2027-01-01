-- Offline provider test. Typing starts one empty preload; Enter atomically
-- publishes the question for that already-running helper.
local actions, files, streams, rows, rewritten = {}, {}, {}, {}, nil
local now = 1234
noctalia = {
    getenv = function() return "/tmp" end,
    pluginDir = function() return "/home/test's plugins" end,
    nowMs = function() now = now + 1 return now end,
    mkdirAll = function() return true end,
    writeFile = function(path, data) files[path] = data return true end,
    renameFile = function(from, to)
        if files[from] == nil then return false end
        files[to], files[from] = files[from], nil
        return true
    end,
    fileExists = function(path) return files[path] ~= nil end,
    removeFile = function(path) files[path] = nil end,
    runAsync = function(args) table.insert(actions, args) return true end,
    runStream = function(cmd, callback)
        table.insert(streams, {cmd = cmd, callback = callback})
        return true
    end,
    json = {decode = function(value) return value end},
    string = {trim = function(s) return s:match("^%s*(.-)%s*$") end}
}
launcher = {
    setResults = function(_, results) rows = results end,
    setQuery = function(text) rewritten = text end
}
package.loaded["./launcher.luau"] = dofile("launcher.luau")
dofile("provider.luau")

local function marker()
    for path in pairs(files) do
        if path:match("/ask%-%w+%-%d+$") then return path end
    end
end

onQuery("")
assert(#streams == 1, "empty first query should start preload")
local first = marker()
assert(first and files[first] == "", "preload marker should contain no question")
assert(rows[1].id == "hint" and rows[2].id == "setup", "empty state keeps hint and setup")
local firstCallback = streams[1].callback
firstCallback({title = "Ready", ready = true})
assert(rows[1].id == "hint" and rows[2].id == "setup", "ready preload keeps empty hint")

local question = "what's $(date) in Tokyo?"
onQuery("what")
onQuery(question)
assert(#streams == 1, "typing and edits reuse the preload")
for path, data in pairs(files) do
    assert(path == first and data == "", "typing must not publish drafts")
end
assert(rows[1].id == "ask" and rows[2].id == "setup", "typed question keeps ask and setup")
assert(not streams[1].cmd:find(question, 1, true), "question must not enter helper command")
firstCallback({title = "Ready", ready = true})
assert(rows[1].id == "ask" and rows[2].id == "setup", "ready status preserves typed ask row")

onActivate("ask")
local sent
for path, data in pairs(files) do
    if path:match("%.send$") then sent = path assert(data == question) end
end
assert(sent == first .. ".send", "Enter should publish question beside its marker")
assert(#streams == 1, "Enter must reuse the loading preload")
assert(rows[1].id == "waiting")
onActivate("waiting")
assert(marker() == first and files[sent] == question, "waiting activation is harmless")
onActivate("ask")
assert(#streams == 1, "duplicate submit must not start another helper")

firstCallback({title = "Could not answer", finished = true, detail = "offline"})
assert(rows[1].id == "back")
onActivate("back")
assert(next(files) == nil, "Back should remove marker and pending send")
assert(rows[1].id == "ask" and rows[2].id == "setup", "Back returns to editable question")
firstCallback({title = "late response"})
assert(rows[1].id == "ask", "cancelled callback must not replace current rows")

onActivate("ask")
assert(#streams == 2, "submitting after Back should rewarm")
local second = marker()
assert(second and second ~= first and files[second] == "")
local secondCallback = streams[2].callback
onQuery("different question")
assert(not files[second] and not files[second .. ".send"], "editing after submit cancels the previous request")
assert(#streams == 3, "new query after submission should start a new preload")
local third = marker()
assert(third and third ~= second and files[third] == "")
secondCallback({title = "stale status"})
assert(rows[1].id == "ask", "callback from prior preload must be ignored")

onActivate("setup")
assert(next(files) == nil, "setup releases the warm browser")
assert(actions[#actions][3] == "--setup", "setup remains available during preload")
onQuery("new")
assert(#streams == 4 and marker(), "opening again preloads a fresh session")
onActivate("ask")
assert(#streams == 4 and files[marker() .. ".send"] == "new", "early Enter uses the existing warmup")
streams[4].callback({title = "Ready", ready = true})
assert(rows[1].id == "waiting", "late ready must not re-enable submit")
onExit()
assert(next(files) == nil, "exit should clean up the active marker")
local before = rows
streams[4].callback({title = "after exit"})
assert(rows == before, "callback after exit must be ignored")

print("Launcher preload tests passed")

for id, title in pairs({gemini = "Gemini", deepseek = "DeepSeek"}) do
    package.loaded["./launcher.luau"] = dofile("launcher.luau")
    dofile(id .. ".luau")
    onQuery("private draft")
    assert(rows[1].title:find("Ask " .. title, 1, true))
    local path = marker()
    assert(path:find("/ask-" .. id .. "-", 1, true))
    assert(streams[#streams].cmd:match("'" .. id .. "'$"))
    assert(not files[path .. ".send"])
    onActivate("ask")
    assert(files[path .. ".send"] == "private draft")
    onExit()
    assert(not next(files))
    onQuery("")
    onActivate("setup")
    assert(actions[#actions][3] == "--setup" and actions[#actions][4] == id)
    assert(not next(files))
end
print("Website provider routing and cancellation tests passed")
