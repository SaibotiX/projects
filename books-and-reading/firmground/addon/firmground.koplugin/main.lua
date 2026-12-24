--[[--
Firm Ground for KOReader. It finds your page on the walking map of a long book, puts up a small
signpost where the ground gets soft, and sends a step to the map only when you say so.

@module koplugin.FirmGround
--]]--

local ButtonDialog = require("ui/widget/buttondialog")
local ConfirmBox = require("ui/widget/confirmbox")
local Dispatcher = require("dispatcher")
local Event = require("ui/event")
local InfoMessage = require("ui/widget/infomessage")
local InputDialog = require("ui/widget/inputdialog")
local NetworkMgr = require("ui/network/manager")
local Notification = require("ui/widget/notification")
local TextViewer = require("ui/widget/textviewer")
local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")
local rapidjson = require("rapidjson")
local _ = require("gettext")

local AWAY = 5 * 86400 -- after so many seconds without this book the signpost speaks on opening

local FirmGround = WidgetContainer:extend{
    name = "firmground",
    is_doc_only = true,
}

local folder = debug.getinfo(1, "S").source:match("^@(.*)/[^/]*$") or "."
local Ground = dofile(folder .. "/ground.lua")

-- A missing value in the file is nil here, not a special object.
local function decode(text)
    local ok, content = pcall(rapidjson.decode, text, { null = nil })
    if not ok or type(content) ~= "table" then return end
    local function clean(t)
        for key, value in pairs(t) do
            if value == rapidjson.null then t[key] = nil elseif type(value) == "table" then clean(value) end
        end
        return t
    end
    return clean(content)
end

local function read(name)
    local handle = io.open(folder .. "/" .. name, "r")
    if not handle then return end
    local text = handle:read("*a")
    handle:close()
    return text
end

function FirmGround:init()
    Dispatcher:registerAction("firmground_where", { category = "none", event = "FirmGroundWhere", title = _("Firm Ground: where am I?"), reader = true })
    self.ui.menu:registerToMainMenu(self)
end

function FirmGround:onReaderReady()
    local maps = read("maps.json")
    maps = maps and decode(maps)
    if not maps or not maps.books then
        logger.warn("Firm Ground: maps.json is missing or unreadable")
        return
    end
    -- Maps of the reader's own books, made on the website, lie in a folder of their own.
    if lfs.attributes(folder .. "/own", "mode") == "directory" then
        for name in lfs.dir(folder .. "/own") do
            local own = name:match("%.json$") and decode(read("own/" .. name) or "")
            for __, book in ipairs(own and own.books or {}) do table.insert(maps.books, 1, book) end
        end
    end
    local props = self.ui.doc_props or {}
    self.book = Ground.match(maps.books, props.display_title or props.title, props.authors)
    self.page = self.ui:getCurrentPage()
    if not self.book then return end
    local last = self.ui.doc_settings:readSetting("firmground_last")
    self.ui.doc_settings:saveSetting("firmground_last", os.time())
    -- Searching a long book takes a moment on a slow reader, so the first page is drawn before.
    self.finding = function()
        self:findPlaces()
        if last and os.time() - last > AWAY and Ground.at(self.book, self.places, self.page) then
            self:onFirmGroundWhere()
        end
    end
    UIManager:scheduleIn(1, self.finding)
end

function FirmGround:onCloseDocument()
    if self.finding then UIManager:unschedule(self.finding) end
end

--- Where the stretches lie in this file: by their words where they are found, else by proportion.
function FirmGround:findPlaces()
    local document, count = self.ui.document, self.ui.document:getPageCount()
    local kept = self.ui.doc_settings:readSetting("firmground_places") or {}
    self.places = {}
    self.sure = 0
    local function page_text(n)
        local from = document:getPageXPointer(n)
        local to = n < count and document:getPageXPointer(n + 1) or document:getPageXPointer(n)
        return from and to and document:getTextFromXPointers(from, to)
    end
    local function find(key, words, at)
        local expected = math.floor(1 + (count - 1) * at / self.book.total + 0.5)
        if kept[key] then return document:getPageFromXPointer(kept[key]), kept[key], true end
        -- PDF and pictures have no text to search in this way; there the proportion has to do.
        if words and not document.info.has_pages then
            local page = Ground.find(words, expected, count, page_text)
            if page then
                kept[key] = document:getPageXPointer(page)
                return page, kept[key], true
            end
        end
        return expected, nil, false
    end
    for __, s in ipairs(self.book.stretches) do
        local from, from_spot, sure_from = find(s.id .. "<", s.find, s.from)
        local to, to_spot, sure_to = count, nil, true
        if s.back then to, to_spot, sure_to = find(s.id .. ">", s.back, s.to) end
        self.places[s.id] = { from = from, to = math.max(from, to), spot = from_spot, back = to_spot, sure = sure_from and sure_to }
        if sure_from and sure_to then self.sure = self.sure + 1 end
    end
    self.ui.doc_settings:saveSetting("firmground_places", kept)
    logger.info("Firm Ground:", self.book.title, self.sure, "of", #self.book.stretches, "stretches found by their words")
end

-- Another font size gives other pages; the spots stay.
function FirmGround:onDocumentRerendered()
    if self.places then self:findPlaces() end
end

function FirmGround:onPageUpdate(page)
    local before = self.page
    self.page = page
    if not self.places or not before or page == before then return end
    if G_reader_settings:isTrue("firmground_silent") then return end
    local s, p = Ground.at(self.book, self.places, page)
    if s and s ~= Ground.at(self.book, self.places, before) then
        Notification:notify(Ground.short(s, p, page), Notification.SOURCE_ALWAYS_SHOW)
    end
end

function FirmGround:onFirmGroundWhere()
    if not self.book then
        UIManager:show(InfoMessage:new{ text = _("There is no walking map for this book yet.") })
        return true
    end
    if not self.places then self:findPlaces() end
    local title, text, s, p = Ground.long(self.book, self.places, self.page)
    local viewer
    local buttons = { {
        { text = _("Go on reading"), callback = function() UIManager:close(viewer) end },
    } }
    if s and s.back then
        table.insert(buttons[1], { text = _("Go around"), callback = function()
            UIManager:close(viewer)
            self:goAround(p)
        end })
    end
    -- A book of one's own has no public map, so there is nobody to tell.
    if self.book.slug then
        table.insert(buttons, { { text = _("I stop here"), callback = function()
            UIManager:close(viewer)
            self:share("stopped")
        end } })
    end
    if s and self.book.slug then
        table.insert(buttons[2], { text = _("Say how it was"), callback = function()
            UIManager:close(viewer)
            self:askWord(s)
        end })
    end
    viewer = TextViewer:new{ title = title, title_multilines = true, text = text, buttons_table = buttons, justified = false }
    UIManager:show(viewer)
    return true
end

function FirmGround:goAround(p)
    self.ui.link:addCurrentLocationToStack() -- so that "back" returns to this page
    if p.back then
        self.ui:handleEvent(Event:new("GotoXPointer", p.back, p.back))
    else
        self.ui:handleEvent(Event:new("GotoPage", p.to))
    end
end

function FirmGround:askWord(s)
    local dialog
    local function choose(word)
        return function()
            UIManager:close(dialog)
            self:share(word, s)
        end
    end
    dialog = ButtonDialog:new{
        title = "“" .. s.name .. "”: " .. _("you went on. How was it?"),
        buttons = { {
            { text = _("Glad I did"), callback = choose("glad") },
            { text = _("So-so"), callback = choose("so-so") },
            { text = _("Should have gone around"), callback = choose("sorry") },
        } },
    }
    UIManager:show(dialog)
end

--- Shows what would be sent, and sends it only after a yes.
function FirmGround:share(word, s)
    local step
    if s then
        step = { book = self.book.slug, place = math.floor(1000 * (s.from + s.to) / 2 / self.book.total + 0.5), word = word }
    else
        step = Ground.step(self.book, self.places, self.page, self.ui.document:getPageCount(), word)
    end
    UIManager:show(ConfirmBox:new{
        text = "Give this step to the map?\n\nBook: " .. self.book.title .. "\nPlace: " .. step.place .. " of 1000\nWord: " .. step.word
            .. "\n\nNothing else is sent: no name, no other book. The map only adds one to a count.\nIt goes to " .. self:address(),
        ok_text = _("Give it"),
        ok_callback = function()
            NetworkMgr:runWhenConnected(function() self:send(step) end)
        end,
    })
end

function FirmGround:address()
    return G_reader_settings:readSetting("firmground_address") or (read("address.txt") or ""):gsub("%s+$", "")
end

--- Asks the map server; body is sent when given. Returns the status and the answer.
function FirmGround:ask(path, body)
    local http = require("socket.http")
    local ltn12 = require("ltn12")
    local socketutil = require("socketutil")
    local answer = {}
    local text = body and rapidjson.encode(body)
    socketutil:set_timeout(10, 60)
    local ok, status = http.request{
        url = self:address() .. path,
        method = body and "POST" or "GET",
        headers = body and { ["Content-Type"] = "application/json", ["Content-Length"] = #text } or nil,
        source = body and ltn12.source.string(text) or nil,
        sink = ltn12.sink.table(answer),
    }
    socketutil:reset_timeout()
    return ok and status, table.concat(answer)
end

function FirmGround:send(step)
    local status, answer = self:ask("/api/step", step)
    local said
    if status == 200 then
        said = _("Thank you. Your step is on the map.")
    else
        local decoded = answer and answer ~= "" and decode(answer)
        said = decoded and decoded.error or _("The map could not be reached, and nothing was kept. Try again when you are online.")
    end
    logger.info("Firm Ground: step", step.book, step.place, step.word, "answered", tostring(status))
    UIManager:show(InfoMessage:new{ text = said })
end

function FirmGround:renew()
    NetworkMgr:runWhenConnected(function()
        local status, answer = self:ask("/api/signs")
        local new = status == 200 and decode(answer)
        local said = _("The map could not be reached. The maps you have stay as they are.")
        if new and new.books and #new.books > 0 then
            local handle = io.open(folder .. "/maps.json", "w")
            if handle then
                handle:write(answer)
                handle:close()
                said = #new.books .. " maps are up to date. They count from the next book you open."
            else
                said = _("The new maps could not be written to this device.")
            end
        end
        UIManager:show(InfoMessage:new{ text = said })
    end)
end

function FirmGround:addToMainMenu(menu_items)
    menu_items.firmground = {
        text = _("Firm Ground"),
        sorting_hint = "more_tools",
        sub_item_table = {
            { text = _("Where am I?"), callback = function() self:onFirmGroundWhere() end },
            {
                text = _("Signposts while reading"),
                checked_func = function() return G_reader_settings:nilOrFalse("firmground_silent") end,
                callback = function() G_reader_settings:flipNilOrFalse("firmground_silent") end,
            },
            {
                text = _("I have finished this book"),
                enabled_func = function() return self.book ~= nil and self.book.slug ~= nil end,
                callback = function() self:share("finished") end,
            },
            { text = _("Fetch newer maps"), callback = function() self:renew() end },
            {
                text_func = function() return "Map server: " .. self:address() end,
                keep_menu_open = true,
                callback = function(menu)
                    local dialog
                    dialog = InputDialog:new{
                        title = _("Address of the map server"),
                        input = self:address(),
                        buttons = { {
                            { text = _("Cancel"), id = "close", callback = function() UIManager:close(dialog) end },
                            { text = _("Keep"), is_enter_default = true, callback = function()
                                G_reader_settings:saveSetting("firmground_address", (dialog:getInputText():gsub("[%s/]+$", "")))
                                UIManager:close(dialog)
                                menu:updateItems()
                            end },
                        } },
                    }
                    UIManager:show(dialog)
                    dialog:onShowKeyboard()
                end,
            },
        },
    }
end

return FirmGround
