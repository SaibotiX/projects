--[[--
What the add-on knows without KOReader: which map belongs to a book, and what a signpost says.
Places are words from the first word of the story; pages are those of the open book.
--]]--

local Ground = {}

local function bare(text)
    return ((text or ""):lower():gsub("’", ""):gsub("'", ""):gsub("é", "e"):gsub("[^%a%d]+", " "):gsub("^%s+", ""):gsub("%s+$", ""))
end

--- The map for a title and an author as the book's file gives them, or nil.
function Ground.match(books, title, author)
    title, author = " " .. bare(title) .. " ", " " .. bare(author) .. " "
    for __, book in ipairs(books) do
        -- Files spell Russian names in many ways; the first letters agree.
        local family = bare(book.author):match("(%S+)$"):sub(1, 5)
        for ___, name in ipairs({ book.title, book.also }) do
            -- "The" may stand elsewhere or be missing: "Ambassadors, The".
            local wanted = bare(name):gsub("^the ", "")
            if title:find(" " .. wanted .. " ", 1, true) and (author:match("^%s*$") or author:find(" " .. family, 1, true)) then
                return book
            end
        end
    end
end

--- Text as the maps write it: lower case, plain letters and digits, one space between words.
function Ground.plain(text)
    return " " .. text:gsub("[\226][\128][\147-\149\166\175]", " "):gsub("\194\160", " "):lower()
        :gsub("['\128-\255]", ""):gsub("[^a-z0-9]+", " ") .. " "
end

--- The page on which these words begin. page_text(n) gives a page's text; the search starts where the
--- map expects them and goes outwards, at most a sixth of the book, so that it is quick on a slow reader.
function Ground.find(words, expected, count, page_text)
    local kept = {}
    local function plain(n)
        if n < 1 or n > count then return "" end
        if not kept[n] then kept[n] = Ground.plain(page_text(n) or "") end
        return kept[n]
    end
    for __, most in ipairs({ 9, 5 }) do
        if most == 9 or #words > 5 then
            local wanted = " " .. table.concat(words, " ", 1, math.min(most, #words)) .. " "
            for away = 0, math.ceil(count / 6) do
                for ___, n in ipairs(away == 0 and { expected } or { expected - away, expected + away }) do
                    local here = plain(n)
                    -- The words may run over to the next page.
                    local at = (here .. plain(n + 1):sub(2)):find(wanted, 1, true)
                    if at and at < #here then return n end
                end
            end
        end
    end
end

local function pages(n)
    return n == 1 and "1 page" or n .. " pages"
end
Ground.pages = pages

--- The stretch at a page; places[id] = {from = page, to = page, sure = boolean}. "to" is the page where it carries again.
function Ground.at(book, places, page)
    for __, s in ipairs(book.stretches) do
        local p = places[s.id]
        if p and page >= p.from and (page < p.to or (page == p.to and p.from == p.to)) then return s, p end
    end
end

--- The next stretch after a page.
function Ground.next(book, places, page)
    for __, s in ipairs(book.stretches) do
        local p = places[s.id]
        if p and p.from > page then return s, p end
    end
end

--- One line for the top of the page.
function Ground.short(s, p, page)
    local about = p.sure and "" or "about "
    return s.kind .. ": " .. s.name .. ". " .. about .. pages(math.max(1, p.to - page))
        .. (({ around = ". There is a way around.", stop = ". You may stop here.", on = ". Go on, it is worth it." })[s.advice] or ".")
end

--- Everything a person wants to know at a page: title, text.
function Ground.long(book, places, page)
    local s, p = Ground.at(book, places, page)
    if s then
        local left = math.max(1, p.to - page)
        local about = p.sure and "" or "about "
        return "Soft ground. " .. about .. (left == 1 and "1 more page" or left .. " more pages") .. ", then it carries.",
            table.concat({ s.kind .. ": " .. s.name, s.text, s.rests, s.detour and s.detour.title .. "\n" .. s.detour.text,
                s.detour and "What you miss by going around it: " .. s.miss }, "\n\n"), s, p
    end
    s, p = Ground.next(book, places, page)
    if s then
        return "Firm ground here.", "In " .. (p.sure and "" or "about ") .. pages(p.from - page)
            .. " it gets soft, for " .. pages(math.max(1, p.to - p.from)) .. ": " .. s.kind .. ", “" .. s.name
            .. "”. Now you know that it will, and that it ends."
    end
    return "Firm ground until the end.", "Nothing soft is drawn between here and the last page."
end

--- A step for the map: a book, a number, a word. Nothing else. The number is reckoned between the
--- places that were found, because files carry prefaces and licences of their own.
function Ground.step(book, places, page, count, word)
    local before, after = { page = 1, at = 0 }, { page = count, at = book.total }
    for __, s in ipairs(book.stretches) do
        local p = places[s.id]
        if p and p.sure then
            for ___, mark in ipairs({ { page = p.from, at = s.from }, { page = p.to, at = s.to } }) do
                if mark.page <= page and mark.page >= before.page then before = mark end
                if mark.page > page and mark.page < after.page then after = mark end
            end
        end
    end
    local share = (page - before.page) / math.max(1, after.page - before.page)
    local at = before.at + share * (after.at - before.at)
    return { book = book.slug, place = math.max(0, math.min(1000, math.floor(1000 * at / book.total + 0.5))), word = word }
end

return Ground
