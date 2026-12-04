import "CoreLibs/crank"
import "CoreLibs/graphics"
import "config"
import "midi"

local gfx = playdate.graphics
local serviceHost = tanglbitConfig.host or "127.0.0.1"
local servicePort = tanglbitConfig.port or 8000
local worldId = tanglbitConfig.world or "crossroads_sponsor"
local worldTitle = worldId

local connection
local nextRequest
local apiKey
local notice
local musicSequence
local passage
local knowledgeLine
local choiceIndex = 0
local proseOffset = 0
local proseHeight = 0
local proseTop, proseWidth = 34, 368
local proseBottom = 146
local proseViewport = proseBottom - proseTop
local menuTop, menuRows = 156, 2

local function request(method, path, payload, onSuccess, onFailure)
    local http = playdate.network.http.new(
        serviceHost, servicePort, false, "Play a story on the StoryTangl service"
    )
    if not http then
        onFailure("Connection permission unavailable.")
        return
    end

    connection = http
    local chunks = {}

    local function readAvailable()
        local bytes = http:getBytesAvailable()
        if bytes > 0 then
            chunks[#chunks + 1] = http:read(bytes)
        end
    end

    local function finish()
        if connection ~= http then
            return
        end

        readAvailable()
        local code = http:getResponseStatus()
        local err = http:getError()
        connection = nil
        http:close()

        if not code or code == 0 then
            onFailure(err or "No response from StoryTangl.")
        elseif code ~= 200 then
            onFailure("StoryTangl returned HTTP " .. code)
        else
            onSuccess(table.concat(chunks))
        end
    end

    http:setConnectTimeout(5)
    http:setRequestCallback(readAvailable)
    http:setRequestCompleteCallback(finish)
    http:setConnectionClosedCallback(finish)

    local headers = { ["X-API-Key"] = apiKey }
    local queued, err
    if method == "POST" then
        headers["Content-Type"] = "application/json"
        queued, err = http:post(path, headers, payload and json.encode(payload) or "")
    else
        queued, err = http:get(path, headers)
    end

    if not queued then
        connection = nil
        http:close()
        onFailure(err or "Could not send the request.")
    end
end

local function requestJSON(method, path, payload, onSuccess)
    notice = "Contacting StoryTangl..."
    request(method, path, payload, function(body)
        local ok, data = pcall(json.decode, body)
        if ok and type(data) == "table" then
            notice = nil
            onSuccess(data)
        else
            notice = "Invalid StoryTangl response."
        end
    end, function(err)
        notice = err
    end)
end

local function saveDownload(filename, body)
    local file, err = playdate.file.open(filename, playdate.file.kFileWrite)
    if not file then
        return nil, err or "Could not open the media file."
    end
    local written, writeError = file:write(body)
    file:close()
    if written ~= #body then
        playdate.file.delete(filename)
        return nil, writeError or "Could not write the complete media file."
    end
    return written
end

local function musicFailure(err)
    print("TanglBit music: " .. err)
end

local function playMusic(body, loop)
    local written, err = saveDownload("story-theme.mid", body)
    if not written then
        musicFailure(err)
        return
    end

    local ok, sequence = pcall(tanglbitMidiSequence, body)
    if not ok then
        musicFailure(sequence)
        return
    end
    if loop then
        sequence:setLoops(0, sequence:getLength(), 0)
    end
    musicSequence = sequence
    sequence:play()
    print("TanglBit music: playing " .. written .. " downloaded bytes.")
end

local function showIllustration(body)
    playdate.file.mkdir("images")
    local written, err = saveDownload("images/story-plate.pdi", body)
    if not written then
        return err
    end
    local ok, illustration = pcall(playdate.datastore.readImage, "images/story-plate")
    if not ok or not illustration then
        return "Could not decode the downloaded PDI."
    end
    local width, height = illustration:getSize()
    if width > 128 or height > proseViewport then
        return "The downloaded illustration exceeds the probe layout."
    end
    passage.image = illustration
    passage.textWidth = proseWidth - width - 8
    local _, heightWithImage = gfx.getTextSizeForMaxWidth(passage.prose, passage.textWidth)
    proseHeight = heightWithImage
    choiceIndex = proseHeight <= proseViewport and #passage.choices > 0 and 1 or 0
    print("TanglBit illustration: loaded " .. width .. "x" .. height .. " from " ..
        written .. " downloaded bytes.")
end

local function queueKnowledge(envelope, afterKnowledge)
    local metadata = envelope.metadata or {}
    local infoState = metadata.info_state or {}
    for _, channel in ipairs(infoState.available_channels or {}) do
        if channel == "ui-knowledge" then
            knowledgeLine = "What you know   Loading..."
            return function()
                local function unavailable(reason)
                    knowledgeLine = "What you know   Unavailable"
                    print("TanglBit knowledge: " .. reason)
                    nextRequest = afterKnowledge
                end
                request("GET", "/api/v2/story/info?channels=ui-knowledge", nil, function(body)
                    local ok, data = pcall(json.decode, body)
                    if ok and type(data) == "table" and type(data.sections) == "table" then
                        for _, section in ipairs(data.sections) do
                            local value = section.value
                            if section.section_id == "knowledge" and value
                                and value.value_type == "kv_list"
                                and type(value.items) == "table" and value.items[1] then
                                local row = value.items[1]
                                knowledgeLine = section.title .. "   " .. row.key .. ": " .. tostring(row.value)
                                nextRequest = afterKnowledge
                                return
                            end
                        end
                    end
                    unavailable("StoryTangl returned no knowledge readout.")
                end, unavailable)
            end
        end
    end
    return afterKnowledge
end

local function showPassage(envelope, afterIllustration)
    if type(envelope.fragments) ~= "table" then
        notice = "StoryTangl did not return a passage."
        return
    end

    local paragraphs, choices = {}, {}
    local illustrationUrl, avatarUrl
    for _, fragment in ipairs(envelope.fragments) do
        local kind = fragment.fragment_type
        if (kind == "content" or kind == "block" or kind == "attributed")
            and type(fragment.content) == "string" then
            local text = fragment.content
            if kind == "attributed" then
                -- Bold speaker label; doubled markers draw literally.
                text = "*" .. fragment.who:gsub("[*_]", "%0%0") .. ":* " .. text
            end
            paragraphs[#paragraphs + 1] = text
        elseif fragment.fragment_type == "choice" and fragment.step == envelope.step
            and fragment.available
            and type(fragment.edge_id) == "string" then
            choices[#choices + 1] = fragment
        elseif fragment.fragment_type == "media" and fragment.step == envelope.step
            and fragment.media_format == "pdi"
            and type(fragment.url) == "string" and fragment.url:match("^/media/") then
            if fragment.media_role == "narrative_im" then
                illustrationUrl = fragment.url
            elseif fragment.media_role == "avatar_im" then
                avatarUrl = fragment.url
            end
        end
    end

    local prose = table.concat(paragraphs, "\n\n")
    local _, height = gfx.getTextSizeForMaxWidth(prose, proseWidth)
    passage = { prose = prose, choices = choices, textWidth = proseWidth }
    knowledgeLine = nil
    afterIllustration = queueKnowledge(envelope, afterIllustration)
    proseTop = knowledgeLine and 50 or 34
    proseViewport = proseBottom - proseTop
    -- A page with no prose is a menu: its choices take the reading area.
    menuTop = prose == "" and proseTop or 156
    menuRows = (214 - menuTop) // 24
    proseHeight = height
    proseOffset = 0
    choiceIndex = height <= proseViewport and #choices > 0 and 1 or 0

    illustrationUrl = prose ~= "" and (illustrationUrl or avatarUrl)
    nextRequest = afterIllustration
    if illustrationUrl then
        nextRequest = function()
            local function finished(err)
                if err then
                    print("TanglBit image: " .. err)
                end
                nextRequest = afterIllustration
            end
            request("GET", illustrationUrl, nil, function(body)
                finished(showIllustration(body))
            end, finished)
        end
    end
end

local function startStory()
    requestJSON("POST", "/api/v2/story/create?world_id=" .. worldId, nil, function(envelope)
        local title = envelope.metadata and envelope.metadata.world_title
        worldTitle = type(title) == "string" and title ~= "" and title or worldId
        local cue = envelope.presentation and envelope.presentation.music
        local startMusic
        if type(cue) == "table" and cue.mime_type == "audio/midi"
            and type(cue.url) == "string" and cue.url:match("^/media/") then
            local loop = cue.staging_hints and cue.staging_hints.media_timing == "loop"
            startMusic = function()
                request("GET", cue.url, nil, function(body)
                    playMusic(body, loop)
                end, musicFailure)
            end
        end
        showPassage(envelope, startMusic)
    end)
end

local function createPlayer()
    requestJSON("POST", "/api/v2/user/create", nil, function(player)
        if type(player.api_key) == "string" then
            apiKey = player.api_key
            nextRequest = startStory
        else
            notice = "StoryTangl did not return an API key."
        end
    end)
end

local function navigate(direction)
    local lastOffset = math.max(0, proseHeight - proseViewport)
    if direction > 0 and proseOffset < lastOffset then
        proseOffset = math.min(lastOffset, proseOffset + 24)
    elseif direction > 0 then
        choiceIndex = math.min(#passage.choices, choiceIndex + 1)
    elseif choiceIndex > 1 then
        choiceIndex = choiceIndex - 1
    elseif choiceIndex == 1 and lastOffset > 0 then
        choiceIndex = 0
    elseif proseOffset > 0 then
        proseOffset = math.max(0, proseOffset - 24)
    end
end

local function handleInput(crank)
    if not passage then
        if playdate.buttonJustPressed(playdate.kButtonA) then
            if apiKey then
                startStory()
            else
                createPlayer()
            end
        elseif playdate.buttonJustPressed(playdate.kButtonB) then
            requestJSON("GET", "/api/v2/system/info", nil, function(info)
                notice = "Connected to StoryTangl " .. info.version
            end)
        end
        return
    end

    if playdate.buttonJustPressed(playdate.kButtonB) then
        passage, notice = nil, nil
        if musicSequence then
            musicSequence:stop()
            musicSequence:allNotesOff()
            musicSequence = nil
        end
        return
    end

    if playdate.buttonJustPressed(playdate.kButtonDown) or crank > 0 then
        navigate(1)
    elseif playdate.buttonJustPressed(playdate.kButtonUp) or crank < 0 then
        navigate(-1)
    end

    if playdate.buttonJustPressed(playdate.kButtonA) and choiceIndex > 0 and not notice then
        local choice = passage.choices[choiceIndex]
        requestJSON("POST", "/api/v2/story/do", { edge_id = choice.edge_id }, showPassage)
    end
end

local function drawPassage()
    gfx.drawTextInRect(worldTitle, 16, 6, proseWidth, 20, 0, "...")
    if knowledgeLine then
        gfx.drawText(knowledgeLine, 16, 26)
    end
    gfx.drawLine(16, proseTop - 4, 384, proseTop - 4)

    if passage.prose ~= "" then
        gfx.setClipRect(16, proseTop, passage.textWidth, proseViewport)
        gfx.drawTextInRect(passage.prose, 16, proseTop - proseOffset, passage.textWidth, proseHeight)
        gfx.clearClipRect()
        if passage.image then
            local width = passage.image:getSize()
            passage.image:draw(384 - width, proseTop)
        end
        gfx.drawLine(16, 150, 384, 150)
    end

    local choices = passage.choices
    if #choices == 0 then
        gfx.drawText("No choices remain.", 16, menuTop + 5)
    else
        local first = math.max(1, choiceIndex - menuRows + 1)
        for index = first, math.min(#choices, first + menuRows - 1) do
            local y = menuTop + (index - first) * 24
            if index == choiceIndex then
                gfx.fillRect(16, y, 368, 22)
                gfx.setImageDrawMode(gfx.kDrawModeFillWhite)
            end
            local choice = choices[index]
            gfx.drawTextInRect(choice.label or choice.text, 22, y + 2, 352, 20, 0, "...")
            gfx.setImageDrawMode(gfx.kDrawModeCopy)
        end
        if #choices > menuRows then
            gfx.drawTextAligned(math.max(1, choiceIndex) .. "/" .. #choices, 384, menuTop + menuRows * 24 - 1,
                kTextAlignment.right)
        end
    end

    local footer = "Up/Down or crank"
    if choiceIndex > 0 then
        footer = footer .. "   A Choose"
    elseif #choices > 0 and proseOffset >= proseHeight - proseViewport then
        footer = footer .. "   Down to choices"
    end
    gfx.drawText(notice or (footer .. "   B Home"), 16, 220)
end

function playdate.update()
    local crank = playdate.getCrankTicks(12)
    gfx.clear(gfx.kColorWhite)
    if passage then
        drawPassage()
    else
        gfx.drawTextAligned("TanglBit", 200, 66, kTextAlignment.center)
        gfx.drawTextAligned("Foo, StoryTangl!", 200, 99, kTextAlignment.center)
        gfx.drawTextAligned("A Play   B Check service", 200, 138, kTextAlignment.center)
        gfx.drawTextAligned(notice or "", 200, 172, kTextAlignment.center)
    end

    -- Opening an HTTP connection may yield for permission, so start it from update().
    if nextRequest and not connection then
        local start = nextRequest
        nextRequest = nil
        start()
    elseif not connection then
        handleInput(crank)
    end
end
