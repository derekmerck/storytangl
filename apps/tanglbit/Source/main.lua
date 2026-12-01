import "CoreLibs/crank"
import "CoreLibs/graphics"

local gfx = playdate.graphics
local serviceHost = "127.0.0.1"
local servicePort = 8000
local worldId = "crossroads_sponsor"

local connection
local nextRequest
local apiKey
local notice
local passage
local choiceIndex = 0
local proseOffset = 0
local proseHeight = 0
local proseTop, proseWidth, proseViewport = 34, 368, 112
local menuRows = 2

local function request(method, path, payload, onSuccess)
    notice = "Contacting StoryTangl..."
    local http = playdate.network.http.new(
        serviceHost, servicePort, false, "Play a story on the StoryTangl service"
    )
    if not http then
        notice = "Connection permission unavailable."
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

        if not code then
            notice = err or "No response from StoryTangl."
        elseif code ~= 200 then
            notice = "StoryTangl returned HTTP " .. code
        else
            local ok, data = pcall(json.decode, table.concat(chunks))
            if ok and type(data) == "table" then
                notice = nil
                onSuccess(data)
            else
                notice = "Invalid StoryTangl response."
            end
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
        notice = err or "Could not send the request."
    end
end

local function showPassage(envelope)
    if type(envelope.fragments) ~= "table" then
        notice = "StoryTangl did not return a passage."
        return
    end

    local paragraphs, choices = {}, {}
    for _, fragment in ipairs(envelope.fragments) do
        if fragment.fragment_type == "content" or fragment.fragment_type == "block" then
            if type(fragment.content) == "string" then
                paragraphs[#paragraphs + 1] = fragment.content
            end
        elseif fragment.fragment_type == "choice" and fragment.step == envelope.step
            and fragment.available
            and type(fragment.edge_id) == "string" then
            choices[#choices + 1] = fragment
        end
    end

    local prose = table.concat(paragraphs, "\n\n")
    local _, height = gfx.getTextSizeForMaxWidth(prose, proseWidth)
    passage = { prose = prose, choices = choices }
    proseHeight = height
    proseOffset = 0
    choiceIndex = height <= proseViewport and #choices > 0 and 1 or 0
end

local function startStory()
    request("POST", "/api/v2/story/create?world_id=" .. worldId, nil, showPassage)
end

local function createPlayer()
    request("POST", "/api/v2/user/create", nil, function(player)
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
    elseif proseOffset > 0 then
        choiceIndex = 0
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
            request("GET", "/api/v2/system/info", nil, function(info)
                notice = "Connected to StoryTangl " .. info.version
            end)
        end
        return
    end

    if playdate.buttonJustPressed(playdate.kButtonB) then
        passage, notice = nil, nil
        return
    end

    if playdate.buttonJustPressed(playdate.kButtonDown) or crank > 0 then
        navigate(1)
    elseif playdate.buttonJustPressed(playdate.kButtonUp) or crank < 0 then
        navigate(-1)
    end

    if playdate.buttonJustPressed(playdate.kButtonA) and choiceIndex > 0 and not notice then
        local choice = passage.choices[choiceIndex]
        request("POST", "/api/v2/story/do", { edge_id = choice.edge_id }, showPassage)
    end
end

local function drawPassage()
    gfx.drawText("Crossroads Inn", 16, 8)
    gfx.drawLine(16, 28, 384, 28)

    gfx.setClipRect(16, proseTop, proseWidth, proseViewport)
    gfx.drawTextInRect(passage.prose, 16, proseTop - proseOffset, proseWidth, proseHeight)
    gfx.clearClipRect()
    gfx.drawLine(16, 150, 384, 150)

    local choices = passage.choices
    if #choices == 0 then
        gfx.drawText("No choices remain.", 16, 161)
    else
        local first = math.max(1, choiceIndex - menuRows + 1)
        for index = first, math.min(#choices, first + menuRows - 1) do
            local y = 156 + (index - first) * 24
            if index == choiceIndex then
                gfx.fillRect(16, y, 368, 22)
                gfx.setImageDrawMode(gfx.kDrawModeFillWhite)
            end
            local choice = choices[index]
            gfx.drawTextInRect(choice.label or choice.text, 22, y + 2, 352, 20, 0, "...")
            gfx.setImageDrawMode(gfx.kDrawModeCopy)
        end
        if #choices > menuRows then
            gfx.drawTextAligned(math.max(1, choiceIndex) .. "/" .. #choices, 384, 203, kTextAlignment.right)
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
        gfx.drawTextAligned("A Play Crossroads Inn   B Check service", 200, 138, kTextAlignment.center)
        gfx.drawTextAligned(notice or "", 200, 172, kTextAlignment.center)
    end

    -- Opening an HTTP connection may yield for permission, so start it from update().
    if nextRequest then
        local start = nextRequest
        nextRequest = nil
        start()
    elseif not connection then
        handleInput(crank)
    end
end
